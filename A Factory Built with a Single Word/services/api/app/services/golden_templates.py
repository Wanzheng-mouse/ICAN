"""Golden Reference Warehouse Templates (Parametric Slot-Based Library).

Provides 3 physically calibrated, dual-end symmetric reference warehouse templates
plus a deterministic requirement-to-template parameter selector:

1. ``symmetric_dual_end_v1`` — 标准双端对称仓（电商 / 通用 / 公共管理）
2. ``pallet_highbay_v1`` — 重型托盘高位仓（制造 / 建材 / 大件 / 汽车）
3. ``compact_cold_3c_v1`` — 紧凑快选冷链/3C 仓（冷链 / 3C / 医药 / 生鲜）

Every generated scenario strictly conforms to ``ScenarioData`` (schema_version="1.0",
no extra top-level keys) and embeds tuning parameters (speed_factor, inbound_ratio,
order_release_interval, template_id) cleanly inside component ``properties``.
"""

from __future__ import annotations

import re
from typing import Any

from app.services.navigation_graph import build_navigation_graph, validate_navigation_graph

GOLDEN_TEMPLATES: dict[str, dict[str, Any]] = {
    "symmetric_dual_end_v1": {
        "template_id": "symmetric_dual_end_v1",
        "name": "双端对称标准黄金样板仓",
        "industry": "通用 / 电商",
        "description": "收发双端均配备独立机械臂与零间隙传送带，2×6 标准货架 + 料箱/托盘混编车队 + 纯正交路网。",
        "defaults": {
            "rack_rows": 2,
            "rack_cols": 6,
            "inbound_arms": 2,
            "outbound_arms": 2,
            "agv_count": 9,
            "charger_count": 2,
            "agv_speed_factor": 1.0,
            "inbound_ratio": 0.4,
            "order_release_interval": 2.0,
            "agv_mix": "mixed",
            "inbound_arm_type": "industrial",
            "outbound_arm_type": "palletizing",
        },
        "keywords": ["电商", "通用", "综合", "公共", "retail", "ecommerce", "general"],
    },
    "pallet_highbay_v1": {
        "template_id": "pallet_highbay_v1",
        "name": "重型托盘高位仓样板",
        "industry": "制造 / 建材 / 大件",
        "description": "3×5 高密度托盘货架 + 重载托盘叉车 AMR 车队 + 双端码垛/拆垛大臂 + 扩容充电区。",
        "defaults": {
            "rack_rows": 3,
            "rack_cols": 5,
            "inbound_arms": 2,
            "outbound_arms": 2,
            "agv_count": 10,
            "charger_count": 3,
            "agv_speed_factor": 0.92,
            "inbound_ratio": 0.45,
            "order_release_interval": 2.4,
            "agv_mix": "pallet",
            "inbound_arm_type": "palletizing",
            "outbound_arm_type": "palletizing",
        },
        "keywords": [
            "制造",
            "托盘",
            "重型",
            "建材",
            "大件",
            "汽车",
            "化工",
            "工业",
            "pallet",
            "heavy",
            "manufacturing",
        ],
    },
    "compact_cold_3c_v1": {
        "template_id": "compact_cold_3c_v1",
        "name": "紧凑快选冷链 / 3C 样板仓",
        "industry": "冷链 / 3C / 医药",
        "description": "紧凑闭环 2×5 货架 + 高速料箱 AMR + 双端协作机械臂，适合高频小件快进快出。",
        "defaults": {
            "rack_rows": 2,
            "rack_cols": 5,
            "inbound_arms": 2,
            "outbound_arms": 2,
            "agv_count": 8,
            "charger_count": 2,
            "agv_speed_factor": 1.18,
            "inbound_ratio": 0.35,
            "order_release_interval": 1.6,
            "agv_mix": "tote",
            "inbound_arm_type": "cobot",
            "outbound_arm_type": "cobot",
        },
        "keywords": [
            "冷链",
            "3c",
            "3C",
            "医药",
            "电子",
            "生鲜",
            "食品",
            "半导体",
            "cold",
            "pharma",
            "electronics",
        ],
    },
}


def list_golden_templates() -> list[dict[str, Any]]:
    """Return metadata for all curated golden reference templates."""
    return [
        {
            "template_id": meta["template_id"],
            "name": meta["name"],
            "industry": meta["industry"],
            "description": meta["description"],
            "defaults": dict(meta["defaults"]),
        }
        for meta in GOLDEN_TEMPLATES.values()
    ]


def extract_prompt_overrides(text: str) -> dict[str, Any]:
    """Deterministically parse explicit counts/speeds/ratios from a user prompt."""
    if not text:
        return {}
    overrides: dict[str, Any] = {}
    patterns: list[tuple[str, str, type]] = [
        ("agv_count", r"(\d{1,2})\s*台?\s*(?:agv|amr|小车|搬运车|机器人)", int),
        ("rack_rows", r"(\d)\s*排\s*货架", int),
        ("rack_cols", r"(\d)\s*列\s*货架", int),
        ("charger_count", r"(\d)\s*(?:个|台)\s*充电桩", int),
        ("inbound_arms", r"收货(?:区|端|侧)?\D{0,4}(\d)\s*台?\s*机械臂", int),
        ("outbound_arms", r"发货(?:区|端|侧)?\D{0,4}(\d)\s*台?\s*机械臂", int),
        ("agv_speed_factor", r"速度(?:倍率)?\D{0,4}(\d(?:\.\d{1,2})?)\s*[xX倍]", float),
        ("inbound_ratio_pct", r"入库(?:比例|占比|订单)?\D{0,4}(\d{1,2})\s*%", int),
    ]
    for key, pat, caster in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            overrides[key] = caster(m.group(1))
    # Total arm count fallback (split symmetrically across inbound/outbound)
    if "inbound_arms" not in overrides and "outbound_arms" not in overrides:
        m_arm = re.search(r"(\d)\s*台?\s*机械臂", text)
        if m_arm:
            total = max(2, min(4, int(m_arm.group(1))))
            overrides["inbound_arms"] = max(1, total // 2)
            overrides["outbound_arms"] = max(1, total - overrides["inbound_arms"])
    # Qualitative speed cues when no explicit multiplier was specified
    if "agv_speed_factor" not in overrides:
        if any(w in text for w in ("高速", "极速", "加快", "更快", "快速", "高效")):
            overrides["agv_speed_factor"] = 1.25
        elif any(w in text for w in ("节能", "低速", "慢速", "稳妥")):
            overrides["agv_speed_factor"] = 0.85
    if "inbound_ratio_pct" in overrides:
        overrides["inbound_ratio"] = round(
            max(0.15, min(0.75, overrides.pop("inbound_ratio_pct") / 100.0)), 2
        )
    return overrides


def select_template_and_params(
    profile: dict[str, Any] | None,
    strategy: str = "balanced",
    deployment: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any]]:
    """Deterministically map a requirement profile + strategy into a golden template & safe params."""
    prof = profile or {}
    dep = deployment or {}
    raw_text = " ".join(
        str(prof.get(k) or "")
        for k in ("industry", "requirement", "raw_text", "cargo_type", "warehouse_type", "summary")
    )
    haystack = raw_text.lower()

    selected_id = "symmetric_dual_end_v1"
    for tid in ("compact_cold_3c_v1", "pallet_highbay_v1"):
        if any(kw.lower() in haystack for kw in GOLDEN_TEMPLATES[tid]["keywords"]):
            selected_id = tid
            break

    params = dict(GOLDEN_TEMPLATES[selected_id]["defaults"])

    daily_orders = int(prof.get("daily_orders") or 3000)
    peak_per_hr = int(prof.get("peak_orders_per_hour") or max(120, daily_orders // 10))

    # Scale fleet & racks within validated slot bounds
    if daily_orders >= 8000 or peak_per_hr >= 800:
        params["agv_count"] = max(params["agv_count"], 12)
        params["charger_count"] = max(params["charger_count"], 3)
        params["rack_rows"] = min(3, max(params["rack_rows"], 3))
    elif daily_orders <= 1500:
        params["agv_count"] = max(4, min(params["agv_count"], 6))

    # Strategy tuning (never alters physical validity)
    if strategy == "throughput":
        params["agv_count"] = min(14, params["agv_count"] + 2)
        params["agv_speed_factor"] = round(min(1.4, params["agv_speed_factor"] * 1.15), 2)
        params["order_release_interval"] = round(
            max(1.0, params["order_release_interval"] * 0.75), 2
        )
        params["inbound_arms"] = 2
        params["outbound_arms"] = 2
    elif strategy == "energy_saver":
        params["agv_count"] = max(4, params["agv_count"] - 1)
        params["agv_speed_factor"] = round(max(0.75, params["agv_speed_factor"] * 0.85), 2)
        params["order_release_interval"] = round(
            min(4.0, params["order_release_interval"] * 1.25), 2
        )

    # Apply explicit profile fields extracted upstream (incl. floorplan vision)
    if isinstance(prof.get("tote_agv_count"), (int, float)) and int(prof["tote_agv_count"]) > 0:
        params["agv_count"] = max(2, min(16, int(prof["tote_agv_count"])))
    elif isinstance(prof.get("agv_count"), (int, float)) and int(prof["agv_count"]) > 0:
        params["agv_count"] = max(2, min(16, int(prof["agv_count"])))
    if isinstance(prof.get("charger_count"), (int, float)) and int(prof["charger_count"]) > 0:
        params["charger_count"] = max(1, min(4, int(prof["charger_count"])))
    if (
        isinstance(prof.get("robotic_arm_count"), (int, float))
        and int(prof["robotic_arm_count"]) >= 2
    ):
        total_arms = max(2, min(4, int(prof["robotic_arm_count"])))
        params["inbound_arms"] = max(1, total_arms // 2)
        params["outbound_arms"] = max(1, total_arms - params["inbound_arms"])
    # Map floorplan-detected rack_count into rack_rows x rack_cols
    physical = prof.get("physical") if isinstance(prof.get("physical"), dict) else {}
    rack_count = physical.get("rack_count")
    if isinstance(rack_count, (int, float)) and int(rack_count) >= 3:
        rc = max(3, min(18, int(rack_count)))
        if rc <= 6:
            params["rack_rows"] = 1
            params["rack_cols"] = rc
        elif rc <= 12:
            params["rack_rows"] = 2
            params["rack_cols"] = max(3, min(6, (rc + 1) // 2))
        else:
            params["rack_rows"] = 3
            params["rack_cols"] = max(3, min(6, (rc + 2) // 3))

    # Honor explicit user prompt overrides (e.g. "12台AGV、3排货架、速度1.2倍、入库50%")
    prompt_ov = extract_prompt_overrides(raw_text)
    for k, v in prompt_ov.items():
        if k in (
            "agv_count",
            "rack_rows",
            "rack_cols",
            "inbound_arms",
            "outbound_arms",
            "charger_count",
        ):
            lo, hi = {
                "agv_count": (2, 16),
                "rack_rows": (1, 3),
                "rack_cols": (3, 6),
                "inbound_arms": (1, 2),
                "outbound_arms": (1, 2),
                "charger_count": (1, 4),
            }[k]
            params[k] = max(lo, min(hi, int(v)))
        elif k == "agv_speed_factor":
            params[k] = round(max(0.6, min(1.6, float(v))), 2)
        elif k == "inbound_ratio":
            params[k] = round(max(0.15, min(0.75, float(v))), 2)

    # Optional explicit deployment overrides from LLM guidance
    if isinstance(dep.get("storage_rows"), (int, float)) and "rack_rows" not in dep:
        params["rack_rows"] = max(1, min(3, int(dep["storage_rows"])))
    for key, lo, hi in (
        ("agv_count", 2, 16),
        ("charger_count", 1, 4),
        ("rack_rows", 1, 3),
        ("rack_cols", 3, 6),
        ("inbound_arms", 1, 2),
        ("outbound_arms", 1, 2),
    ):
        val = dep.get(key)
        if isinstance(val, (int, float)):
            params[key] = max(lo, min(hi, int(val)))

    if isinstance(dep.get("agv_speed_factor"), (int, float)):
        params["agv_speed_factor"] = round(max(0.6, min(1.6, float(dep["agv_speed_factor"]))), 2)
    if isinstance(dep.get("inbound_ratio"), (int, float)):
        params["inbound_ratio"] = round(max(0.15, min(0.75, float(dep["inbound_ratio"]))), 2)

    return selected_id, params


def build_warehouse_from_template(
    template_id: str = "symmetric_dual_end_v1",
    *,
    name: str | None = None,
    rack_rows: int | None = None,
    rack_cols: int | None = None,
    inbound_arms: int | None = None,
    outbound_arms: int | None = None,
    agv_count: int | None = None,
    charger_count: int | None = None,
    agv_speed_factor: float | None = None,
    inbound_ratio: float | None = None,
    order_release_interval: float | None = None,
    canvas_width: int = 1800,
    canvas_height: int = 1200,
) -> dict[str, Any]:
    """Generate a ScenarioData-valid dual-end symmetric warehouse from a named golden template."""
    meta = GOLDEN_TEMPLATES.get(template_id) or GOLDEN_TEMPLATES["symmetric_dual_end_v1"]
    tid = meta["template_id"]
    d = meta["defaults"]

    rows = max(1, min(3, int(rack_rows if rack_rows is not None else d["rack_rows"])))
    cols = max(3, min(6, int(rack_cols if rack_cols is not None else d["rack_cols"])))
    in_arms = max(1, min(2, int(inbound_arms if inbound_arms is not None else d["inbound_arms"])))
    out_arms = max(
        1, min(2, int(outbound_arms if outbound_arms is not None else d["outbound_arms"]))
    )
    agvs = max(2, min(16, int(agv_count if agv_count is not None else d["agv_count"])))
    chargers = max(
        1, min(4, int(charger_count if charger_count is not None else d["charger_count"]))
    )
    speed_factor = round(
        max(
            0.6,
            min(
                1.6,
                float(agv_speed_factor if agv_speed_factor is not None else d["agv_speed_factor"]),
            ),
        ),
        2,
    )
    in_ratio = round(
        max(
            0.15,
            min(0.75, float(inbound_ratio if inbound_ratio is not None else d["inbound_ratio"])),
        ),
        2,
    )
    release_interval = round(
        max(
            0.8,
            min(
                6.0,
                float(
                    order_release_interval
                    if order_release_interval is not None
                    else d["order_release_interval"]
                ),
            ),
        ),
        2,
    )
    agv_mix = d["agv_mix"]
    in_arm_type = d["inbound_arm_type"]
    out_arm_type = d["outbound_arm_type"]

    prefix = {
        "symmetric_dual_end_v1": "sym",
        "pallet_highbay_v1": "pal",
        "compact_cold_3c_v1": "cold",
    }.get(tid, tid.split("_")[0])
    components: list[dict[str, Any]] = []

    # 1. Top High-Bay Storage Zone (orthogonal matrix with wide aisles)
    rack_w = 180.0
    rack_h = 54.0 if rows >= 3 else 56.0
    row_step = 94.0 if rows >= 3 else 116.0
    rack_y_start = 95.0 if rows >= 3 else 120.0
    rack_x_start = 130.0
    rack_usable_w = canvas_width - 260.0 - rack_w
    col_step = rack_usable_w / max(cols - 1, 1)
    for r_idx in range(rows):
        ry = round(rack_y_start + r_idx * row_step, 1)
        for c_idx in range(cols):
            rx = round(rack_x_start + c_idx * col_step, 1)
            components.append(
                {
                    "id": f"{prefix}-rack-r{r_idx + 1}-c{c_idx + 1}",
                    "type": "shelf",
                    "name": f"货架 R{r_idx + 1}-{c_idx + 1}",
                    "x": rx,
                    "y": ry,
                    "width": rack_w,
                    "height": rack_h,
                    "properties": {"levels": 4 if rows >= 3 else 3, "color": "#3b82f6"},
                }
            )

    # 2. Central Dock-Conveyor Spine (y_center = 795, mathematically flush: 0px gap, 0px overlap)
    spine_cy = 795.0
    dock_h = 70.0
    dock_y = spine_cy - dock_h / 2
    conv_h = 36.0
    conv_y = spine_cy - conv_h / 2
    overlap = 0.0

    recv_x, recv_w = 70.0, 200.0
    sort_x, sort_w, sort_h = 790.0, 220.0, 76.0
    ship_x, ship_w = 1530.0, 200.0

    components.append(
        {
            "id": f"{prefix}-receiving",
            "type": "station",
            "name": "收货月台",
            "x": recv_x,
            "y": dock_y,
            "width": recv_w,
            "height": dock_h,
            "properties": {"station_type": "inbound", "role": "inbound", "color": "#d99b66"},
        }
    )
    components.append(
        {
            "id": f"{prefix}-sort-hub",
            "type": "station",
            "name": "分拣质检台",
            "x": sort_x,
            "y": spine_cy - sort_h / 2,
            "width": sort_w,
            "height": sort_h,
            "properties": {"station_type": "sort", "role": "sort", "color": "#4e8c6e"},
        }
    )
    components.append(
        {
            "id": f"{prefix}-shipping",
            "type": "station",
            "name": "发货月台",
            "x": ship_x,
            "y": dock_y,
            "width": ship_w,
            "height": dock_h,
            "properties": {"station_type": "outbound", "role": "outbound", "color": "#5ea882"},
        }
    )

    in_conv_x = recv_x + recv_w - overlap
    in_conv_w = (sort_x + overlap) - in_conv_x
    components.append(
        {
            "id": f"{prefix}-inbound-conveyor",
            "type": "conveyor",
            "name": "入库传送带",
            "x": in_conv_x,
            "y": conv_y,
            "width": in_conv_w,
            "height": conv_h,
            "properties": {
                "direction": "east",
                "speed": round(10.0 * speed_factor, 1),
                "flow": "inbound",
            },
        }
    )

    out_conv_x = sort_x + sort_w - overlap
    out_conv_w = (ship_x + overlap) - out_conv_x
    components.append(
        {
            "id": f"{prefix}-outbound-conveyor",
            "type": "conveyor",
            "name": "出库传送带",
            "x": out_conv_x,
            "y": conv_y,
            "width": out_conv_w,
            "height": conv_h,
            "properties": {
                "direction": "east",
                "speed": round(10.0 * speed_factor, 1),
                "flow": "outbound",
            },
        }
    )

    # 3. Dual-End Symmetric Workcells (well-spaced, ZERO overlapping safety rings!)
    in_arm_xs = [345.0, 565.0][:in_arms] if in_arms == 2 else [455.0]
    for idx, ax in enumerate(in_arm_xs):
        st_id = f"{prefix}-inbound-station-{idx + 1}"
        st_type = "inbound" if idx == 0 else "qc"
        components.append(
            {
                "id": st_id,
                "type": "station",
                "name": f"入库拆垛工位 {idx + 1}" if idx == 0 else f"入库质检工位 {idx + 1}",
                "x": ax - 65.0,
                "y": 500.0,
                "width": 130.0,
                "height": 60.0,
                "properties": {"station_type": st_type, "role": st_type, "color": "#d99b66"},
            }
        )
        components.append(
            {
                "id": f"{prefix}-inbound-arm-{idx + 1}",
                "type": "arm",
                "name": f"入库机械臂 {idx + 1}",
                "x": ax - 35.0,
                "y": 640.0,
                "width": 70.0,
                "height": 70.0,
                "properties": {
                    "station_id": st_id,
                    "work_mode": "LOAD_AGV",
                    "arm_type": in_arm_type
                    if idx == 0
                    else ("cobot" if in_arm_type != "palletizing" else "palletizing"),
                    "reach_radius": 135.0,
                    "cycle_time": round(4.0 / max(0.7, speed_factor), 2),
                },
            }
        )

    components.append(
        {
            "id": f"{prefix}-pick-center",
            "type": "station",
            "name": "中央拣选台",
            "x": 830.0,
            "y": 500.0,
            "width": 140.0,
            "height": 60.0,
            "properties": {"station_type": "pick", "role": "pick", "color": "#8b9eb7"},
        }
    )

    out_arm_xs = [1125.0, 1345.0][:out_arms] if out_arms == 2 else [1235.0]
    for idx, ax in enumerate(out_arm_xs):
        st_id = f"{prefix}-pack-{idx + 1}"
        components.append(
            {
                "id": st_id,
                "type": "station",
                "name": f"出库打包工位 {idx + 1}",
                "x": ax - 65.0,
                "y": 500.0,
                "width": 130.0,
                "height": 60.0,
                "properties": {"station_type": "pack", "role": "pack", "color": "#c97a63"},
            }
        )
        components.append(
            {
                "id": f"{prefix}-outbound-arm-{idx + 1}",
                "type": "arm",
                "name": f"出库码垛臂 {idx + 1}",
                "x": ax - 35.0,
                "y": 640.0,
                "width": 70.0,
                "height": 70.0,
                "properties": {
                    "station_id": st_id,
                    "work_mode": "UNLOAD_AGV",
                    "arm_type": out_arm_type,
                    "reach_radius": 135.0,
                    "cycle_time": round(4.0 / max(0.7, speed_factor), 2),
                },
            }
        )

    # 4. Fleet Staging (south orthogonal trunk, carries tuning metadata in properties)
    agv_spacing = min(130.0, (canvas_width - 420.0) / max(agvs - 1, 1))
    agv_start_x = (canvas_width - agv_spacing * (agvs - 1)) / 2
    for idx in range(agvs):
        if agv_mix == "tote":
            agv_type = "tote_amr"
        elif agv_mix == "pallet":
            agv_type = "heavy_agv" if idx % 3 == 0 else "pallet_amr"
        else:
            agv_type = "tote_amr" if idx < (agvs + 1) // 2 else "pallet_amr"
        components.append(
            {
                "id": f"{prefix}-agv-{idx + 1}",
                "type": "agv",
                "name": f"AGV-{idx + 1:02d}",
                "x": round(agv_start_x + idx * agv_spacing, 1) - 20.0,
                "y": 900.0,
                "width": 40.0,
                "height": 40.0,
                "properties": {
                    "agv_type": agv_type,
                    "template_id": tid,
                    "speed_factor": speed_factor,
                    "inbound_ratio": in_ratio,
                    "order_release_interval": release_interval,
                },
            }
        )

    # 5. Charging Zone (southeast, clear of main lanes)
    for idx in range(chargers):
        components.append(
            {
                "id": f"{prefix}-charger-{idx + 1}",
                "type": "charger",
                "name": f"充电桩 {idx + 1}",
                "x": 1180.0 + idx * 120.0,
                "y": 1040.0,
                "width": 76.0,
                "height": 68.0,
                "properties": {"role": "charge", "color": "#4e8c6e"},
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
        "template_id": tid,
        "name": name or meta["name"],
        "industry": meta["industry"],
        "params": {
            "rack_rows": rows,
            "rack_cols": cols,
            "inbound_arms": in_arms,
            "outbound_arms": out_arms,
            "agv_count": agvs,
            "charger_count": chargers,
            "agv_speed_factor": speed_factor,
            "inbound_ratio": in_ratio,
            "order_release_interval": release_interval,
        },
        "data": scenario_data,
        "navigation_graph": graph,
        "validation": validation,
        "summary": {
            "racks": rows * cols,
            "inbound_arms": in_arms,
            "outbound_arms": out_arms,
            "conveyors": 2,
            "agvs": agvs,
            "chargers": chargers,
            "agv_speed_factor": speed_factor,
            "inbound_ratio": in_ratio,
            "orthogonal_only": all(
                abs(n_map[e["from"]]["x"] - n_map[e["to"]]["x"]) < 0.1
                or abs(n_map[e["from"]]["y"] - n_map[e["to"]]["y"]) < 0.1
                for n_map in [{n["id"]: n for n in graph.get("nodes", [])}]
                for e in graph.get("edges", [])
                if e.get("from") in n_map and e.get("to") in n_map
            ),
        },
    }


def build_symmetric_warehouse_template(
    *,
    name: str = "双端对称标准黄金样板仓",
    rack_rows: int = 2,
    rack_cols: int = 6,
    inbound_arms: int = 2,
    outbound_arms: int = 2,
    agv_count: int = 9,
    charger_count: int = 2,
    agv_speed_factor: float = 1.0,
    inbound_ratio: float = 0.4,
    canvas_width: int = 1800,
    canvas_height: int = 1200,
) -> dict[str, Any]:
    """Backward-compatible wrapper for the default dual-end symmetric golden template."""
    return build_warehouse_from_template(
        "symmetric_dual_end_v1",
        name=name,
        rack_rows=rack_rows,
        rack_cols=rack_cols,
        inbound_arms=inbound_arms,
        outbound_arms=outbound_arms,
        agv_count=agv_count,
        charger_count=charger_count,
        agv_speed_factor=agv_speed_factor,
        inbound_ratio=inbound_ratio,
        canvas_width=canvas_width,
        canvas_height=canvas_height,
    )


def build_candidate_from_golden_template(
    profile: dict[str, Any] | None,
    strategy: str = "balanced",
    deployment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a ScenarioData-valid candidate scene by selecting a golden template & tuning parameters."""
    tid, params = select_template_and_params(profile, strategy=strategy, deployment=deployment)
    built = build_warehouse_from_template(
        tid,
        rack_rows=params["rack_rows"],
        rack_cols=params["rack_cols"],
        inbound_arms=params["inbound_arms"],
        outbound_arms=params["outbound_arms"],
        agv_count=params["agv_count"],
        charger_count=params["charger_count"],
        agv_speed_factor=params["agv_speed_factor"],
        inbound_ratio=params["inbound_ratio"],
        order_release_interval=params["order_release_interval"],
    )
    return built
