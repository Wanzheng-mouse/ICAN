"""Coordinate-driven warehouse scenario builder from a floorplan blueprint.

Converts normalized [0, 1] bounding-box coordinates extracted by a vision model
from an uploaded warehouse floorplan directly into a ``ScenarioData``-valid 3D
simulation layout with a guaranteed-validated navigation graph.

Falls back gracefully when optional sections (e.g. arms or AGVs) are omitted.
"""

from __future__ import annotations

from typing import Any

from app.services.navigation_graph import build_navigation_graph, validate_navigation_graph


def _clamp01(value: Any, default: float = 0.5) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    return max(0.02, min(0.98, v))


def _clamp_size(value: Any, default: float, lo: float = 0.03, hi: float = 0.45) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, v))


def _to_canvas(
    norm_x: float,
    norm_y: float,
    norm_w: float,
    norm_h: float,
    canvas_w: float,
    canvas_h: float,
    pad: float = 56.0,
) -> tuple[float, float, float, float]:
    """Map normalized [0, 1] top-left box onto canvas pixel coordinates inside padding."""
    inner_w = max(400.0, canvas_w - pad * 2)
    inner_h = max(300.0, canvas_h - pad * 2)
    w = round(max(44.0, norm_w * inner_w), 1)
    h = round(max(40.0, norm_h * inner_h), 1)
    x = round(max(pad, min(canvas_w - pad - w, pad + norm_x * inner_w)), 1)
    y = round(max(pad, min(canvas_h - pad - h, pad + norm_y * inner_h)), 1)
    return x, y, w, h


def is_usable_blueprint(blueprint: Any) -> bool:
    """Return True when a blueprint contains enough real geometry to build a layout."""
    if not isinstance(blueprint, dict):
        return False
    racks = blueprint.get("racks")
    return isinstance(racks, list) and len(racks) >= 1


def build_candidate_from_blueprint(
    blueprint: dict[str, Any],
    profile: dict[str, Any] | None = None,
    strategy: str = "balanced",
    deployment: dict[str, Any] | None = None,
    canvas_width: int = 1800,
    canvas_height: int = 1200,
) -> dict[str, Any]:
    """Build a ScenarioData-valid candidate directly from floorplan normalized coordinates."""
    prof = profile or {}
    dep = deployment or {}
    cw = float(canvas_width)
    ch = float(canvas_height)

    # Strategy tuning parameters (never distorts actual floorplan geometry)
    speed_factor = 1.0
    in_ratio = 0.4
    release_interval = 2.0
    agv_delta = 0
    if strategy == "throughput":
        speed_factor = 1.15
        release_interval = 1.5
        agv_delta = 2
    elif strategy == "energy_saver":
        speed_factor = 0.85
        release_interval = 2.6
        agv_delta = -1

    if isinstance(dep.get("agv_speed_factor"), (int, float)):
        speed_factor = round(max(0.6, min(1.6, float(dep["agv_speed_factor"]))), 2)
    if isinstance(dep.get("inbound_ratio"), (int, float)):
        in_ratio = round(max(0.15, min(0.75, float(dep["inbound_ratio"]))), 2)

    prefix = "fp"
    components: list[dict[str, Any]] = []

    # 1. Storage racks at actual floorplan coordinates
    raw_racks = [r for r in (blueprint.get("racks") or []) if isinstance(r, dict)][:24]
    for idx, r in enumerate(raw_racks):
        nx = _clamp01(r.get("x"), 0.25)
        ny = _clamp01(r.get("y"), 0.25)
        nw = _clamp_size(r.get("w"), 0.10, lo=0.05, hi=0.22)
        nh = _clamp_size(r.get("h"), 0.08, lo=0.04, hi=0.18)
        x, y, w, h = _to_canvas(nx, ny, nw, nh, cw, ch)
        label = str(r.get("label") or f"货架 {idx + 1}")
        components.append(
            {
                "id": f"{prefix}-rack-{idx + 1}",
                "type": "shelf",
                "name": label,
                "x": x,
                "y": y,
                "width": w,
                "height": h,
                "properties": {
                    "levels": 3,
                    "color": "#3b82f6",
                    "layout_source": "floorplan_blueprint",
                },
            }
        )

    # 2. Inbound / Outbound Docks at actual floorplan positions
    raw_in_docks = [d for d in (blueprint.get("inbound_docks") or []) if isinstance(d, dict)][:4]
    raw_out_docks = [d for d in (blueprint.get("outbound_docks") or []) if isinstance(d, dict)][:4]
    if not raw_in_docks:
        raw_in_docks = [{"x": 0.03, "y": 0.36, "w": 0.10, "h": 0.18, "label": "收货月台"}]
    if not raw_out_docks:
        raw_out_docks = [{"x": 0.87, "y": 0.36, "w": 0.10, "h": 0.18, "label": "发货月台"}]

    inbound_station_ids: list[str] = []
    for idx, d in enumerate(raw_in_docks):
        nx = _clamp01(d.get("x"), 0.04)
        ny = _clamp01(d.get("y"), 0.35)
        nw = _clamp_size(d.get("w"), 0.10, lo=0.06, hi=0.20)
        nh = _clamp_size(d.get("h"), 0.10, lo=0.05, hi=0.28)
        x, y, w, h = _to_canvas(nx, ny, nw, nh, cw, ch)
        st_id = f"{prefix}-receiving-{idx + 1}"
        inbound_station_ids.append(st_id)
        components.append(
            {
                "id": st_id,
                "type": "station",
                "name": str(
                    d.get("label")
                    or (f"收货月台 {idx + 1}" if len(raw_in_docks) > 1 else "收货月台")
                ),
                "x": x,
                "y": y,
                "width": w,
                "height": h,
                "properties": {"station_type": "inbound", "role": "inbound", "color": "#d99b66"},
            }
        )

    outbound_station_ids: list[str] = []
    for idx, d in enumerate(raw_out_docks):
        nx = _clamp01(d.get("x"), 0.86)
        ny = _clamp01(d.get("y"), 0.35)
        nw = _clamp_size(d.get("w"), 0.10, lo=0.06, hi=0.20)
        nh = _clamp_size(d.get("h"), 0.10, lo=0.05, hi=0.28)
        x, y, w, h = _to_canvas(nx, ny, nw, nh, cw, ch)
        st_id = f"{prefix}-shipping-{idx + 1}"
        outbound_station_ids.append(st_id)
        components.append(
            {
                "id": st_id,
                "type": "station",
                "name": str(
                    d.get("label")
                    or (f"发货月台 {idx + 1}" if len(raw_out_docks) > 1 else "发货月台")
                ),
                "x": x,
                "y": y,
                "width": w,
                "height": h,
                "properties": {"station_type": "outbound", "role": "outbound", "color": "#5ea882"},
            }
        )

    # 3. Robotic arms placed at actual floorplan coordinates (fallback next to docks)
    raw_in_arms = [a for a in (blueprint.get("inbound_arms") or []) if isinstance(a, dict)][:4]
    raw_out_arms = [a for a in (blueprint.get("outbound_arms") or []) if isinstance(a, dict)][:4]
    for idx, a in enumerate(raw_in_arms):
        ax, ay, _, _ = _to_canvas(
            _clamp01(a.get("x"), 0.14), _clamp01(a.get("y"), 0.35), 0.04, 0.05, cw, ch
        )
        components.append(
            {
                "id": f"{prefix}-inbound-arm-{idx + 1}",
                "type": "arm",
                "name": str(a.get("label") or f"入库机械臂 {idx + 1}"),
                "x": ax,
                "y": ay,
                "width": 70.0,
                "height": 70.0,
                "properties": {
                    "station_id": inbound_station_ids[min(idx, len(inbound_station_ids) - 1)],
                    "work_mode": "LOAD_AGV",
                    "arm_type": "industrial",
                    "reach_radius": 135.0,
                    "cycle_time": round(4.0 / max(0.7, speed_factor), 2),
                },
            }
        )
    for idx, a in enumerate(raw_out_arms):
        ax, ay, _, _ = _to_canvas(
            _clamp01(a.get("x"), 0.82), _clamp01(a.get("y"), 0.35), 0.04, 0.05, cw, ch
        )
        components.append(
            {
                "id": f"{prefix}-outbound-arm-{idx + 1}",
                "type": "arm",
                "name": str(a.get("label") or f"出库码垛臂 {idx + 1}"),
                "x": ax,
                "y": ay,
                "width": 70.0,
                "height": 70.0,
                "properties": {
                    "station_id": outbound_station_ids[min(idx, len(outbound_station_ids) - 1)],
                    "work_mode": "UNLOAD_AGV",
                    "arm_type": "palletizing",
                    "reach_radius": 135.0,
                    "cycle_time": round(4.0 / max(0.7, speed_factor), 2),
                },
            }
        )

    # 4. Chargers at actual floorplan coordinates (fallback bottom-left)
    raw_chargers = [c for c in (blueprint.get("chargers") or []) if isinstance(c, dict)][:6]
    if not raw_chargers:
        raw_chargers = [
            {"x": 0.06 + i * 0.06, "y": 0.84, "label": f"充电桩 {i + 1}"}
            for i in range(max(1, min(4, int(prof.get("charger_count") or 2))))
        ]
    for idx, c in enumerate(raw_chargers):
        cx, cy, _, _ = _to_canvas(
            _clamp01(c.get("x"), 0.08 + idx * 0.06), _clamp01(c.get("y"), 0.84), 0.045, 0.06, cw, ch
        )
        components.append(
            {
                "id": f"{prefix}-charger-{idx + 1}",
                "type": "charger",
                "name": str(c.get("label") or f"充电桩 {idx + 1}"),
                "x": cx,
                "y": cy,
                "width": 76.0,
                "height": 68.0,
                "properties": {"role": "charge", "color": "#4e8c6e"},
            }
        )

    # 5. AGVs placed at detected aisle positions (adjusted by strategy delta)
    raw_agvs = [g for g in (blueprint.get("agvs") or []) if isinstance(g, dict)][:16]
    base_agv_count = len(raw_agvs) or max(2, min(16, int(prof.get("agv_count") or 8)))
    target_agvs = max(2, min(16, base_agv_count + agv_delta))
    for idx in range(target_agvs):
        if idx < len(raw_agvs):
            gx, gy, _, _ = _to_canvas(
                _clamp01(raw_agvs[idx].get("x"), 0.5),
                _clamp01(raw_agvs[idx].get("y"), 0.5),
                0.025,
                0.035,
                cw,
                ch,
            )
        else:
            gx = round(260.0 + (idx % 8) * 150.0, 1)
            gy = round(ch - 140.0 - (idx // 8) * 60.0, 1)
        components.append(
            {
                "id": f"{prefix}-agv-{idx + 1}",
                "type": "agv",
                "name": f"AGV-{idx + 1:02d}",
                "x": gx,
                "y": gy,
                "width": 40.0,
                "height": 40.0,
                "properties": {
                    "agv_type": "tote_amr" if idx < (target_agvs + 1) // 2 else "pallet_amr",
                    "layout_source": "floorplan_blueprint",
                    "speed_factor": speed_factor,
                    "inbound_ratio": in_ratio,
                    "order_release_interval": release_interval,
                },
            }
        )

    scenario_data: dict[str, Any] = {
        "schema_version": "1.0",
        "canvas": {"width": int(canvas_width), "height": int(canvas_height), "scale": 1.0},
        "components": components,
    }
    graph = build_navigation_graph(scenario_data, grid_size=40.0, clearance=24.0)
    validation = validate_navigation_graph(graph)
    graph["validation"] = validation

    return {
        "template_id": "floorplan_blueprint_v1",
        "name": "平面图实景坐标还原仓",
        "industry": str(prof.get("industry") or "通用 / 平面图定制"),
        "params": {
            "rack_rows": max(
                1, min(6, len({round(c["y"] / 120) for c in components if c["type"] == "shelf"}))
            ),
            "rack_cols": len(raw_racks),
            "inbound_arms": len(raw_in_arms),
            "outbound_arms": len(raw_out_arms),
            "agv_count": target_agvs,
            "charger_count": len(raw_chargers),
            "agv_speed_factor": speed_factor,
            "inbound_ratio": in_ratio,
            "order_release_interval": release_interval,
            "layout_source": "floorplan_blueprint",
        },
        "data": scenario_data,
        "navigation_graph": graph,
        "validation": validation,
        "summary": {
            "racks": len(raw_racks),
            "inbound_docks": len(raw_in_docks),
            "outbound_docks": len(raw_out_docks),
            "arms": len(raw_in_arms) + len(raw_out_arms),
            "agvs": target_agvs,
            "chargers": len(raw_chargers),
        },
    }
