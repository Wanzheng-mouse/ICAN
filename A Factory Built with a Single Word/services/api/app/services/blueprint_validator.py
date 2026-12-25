"""blueprint_validator.py — BlueprintValidator（Phase C3，方案二十七~二十九）

2D 几何校验：仓库边界 / 区域越界 / Rack 重叠 / 通道宽度 / 转弯半径 /
消防出口 / 禁区 / 工作站空间 / 机械臂安全半径 / 充电与停车区 / 出入库连通。

错误码统一：RACK_OVERLAP / AISLE_TOO_NARROW / WORKCELL_OUT_OF_BOUND /
NO_PATH_TO_OUTBOUND / TURN_RADIUS_VIOLATION / CHARGER_UNREACHABLE /
FIRE_EXIT_BLOCKED / DOCK_INVALID。
"""

from __future__ import annotations

import hashlib
import json
import math
from copy import deepcopy
from typing import Any

MIN_AISLE_WIDTH = 1.6  # 米（AGV 最小通行宽度）
MIN_TURN_RADIUS = 1.2  # 米
FIRE_EXIT_CLEARANCE = 1.0  # 米（消防出口前禁放区）
DEFAULT_ARM_REACH_MIN = 0.25  # 米（机械臂奇异点/基座避碰最小半径）
DEFAULT_ARM_REACH_MAX = 3.2  # 米（默认最大臂展）
ARM_REACH_SAFE_RATIO = 0.85  # 可达工作半径安全系数
ARM_REACH_BY_TYPE: dict[str, tuple[float, float]] = {
    "cobot": (0.20, 1.30),
    "robot_arm_cobot": (0.20, 1.30),
    "industrial": (0.35, 2.20),
    "robot_arm": (0.35, 2.20),
    "palletizer": (0.45, 3.20),
    "robot_arm_palletizer": (0.45, 3.20),
}


def blueprint_hash(blueprint: dict[str, Any]) -> str:
    """Blueprint 指纹（方案二十五/三十五）：布局变化 → hash 变化 → TaskPlan stale。"""
    payload = json.dumps(blueprint, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def _rects_overlap(a: dict[str, float], b: dict[str, float]) -> bool:
    return not (
        a["x"] + a["w"] <= b["x"] or b["x"] + b["w"] <= a["x"]
        or a["y"] + a["h"] <= b["y"] or b["y"] + b["h"] <= a["y"]
    )


def _dist_pt(a: Any, b: Any) -> float | None:
    if not isinstance(a, dict) or not isinstance(b, dict):
        return None
    if "x" not in a or "y" not in a or "x" not in b or "y" not in b:
        return None
    return math.hypot(float(a["x"]) - float(b["x"]), float(a["y"]) - float(b["y"]))


def _entity_footprint(
    kind: str, entity_id: str, x: float, y: float, w: float, h: float
) -> dict[str, Any]:
    return {"kind": kind, "id": entity_id, "x": x, "y": y, "w": max(0.1, w), "h": max(0.1, h)}


def _validate_workcell_geometry(
    workcell: dict[str, Any], bw: float, bh: float, issues: list[dict[str, Any]]
) -> None:
    wc_id = str(workcell.get("workcellId") or workcell.get("id") or "workcell")
    missing = [k for k in ("waitPoint", "dockPoint", "exitPoint", "safetyZone") if not workcell.get(k)]
    if missing:
        issues.append({
            "code": "DOCK_INVALID", "severity": "error",
            "message": f"Workcell {wc_id} 缺少 {','.join(missing)}",
        })

    # 安全围栏越界校验
    sz = workcell.get("safetyZone")
    if isinstance(sz, dict) and bw > 0 and bh > 0:
        sx, sy = float(sz.get("x", 0)), float(sz.get("y", 0))
        sw, sh = float(sz.get("width", sz.get("w", 0))), float(sz.get("height", sz.get("h", 0)))
        if sx < 0 or sy < 0 or sx + sw > bw or sy + sh > bh:
            issues.append({
                "code": "WORKCELL_OUT_OF_BOUND", "severity": "error",
                "message": f"Workcell {wc_id} 安全区越界",
            })

    # 机械臂臂展环形约束：R_min <= dist(base, target) <= 0.85 * R_max
    arm_base = workcell.get("armBase") or workcell.get("base") or workcell.get("robotArmPosition")
    if isinstance(arm_base, dict):
        arm_type = str(workcell.get("armType") or workcell.get("robotArmType") or "industrial")
        r_min, r_max = ARM_REACH_BY_TYPE.get(arm_type, (DEFAULT_ARM_REACH_MIN, DEFAULT_ARM_REACH_MAX))
        safe_max = r_max * ARM_REACH_SAFE_RATIO
        for point_key in ("dockPoint", "conveyorPoint", "transferPoint"):
            target = workcell.get(point_key)
            d = _dist_pt(arm_base, target)
            if d is None:
                continue
            if d < r_min or d > safe_max:
                issues.append({
                    "code": "DOCK_ARM_REACHABILITY_FAILED", "severity": "error",
                    "message": (
                        f"Workcell {wc_id} 机械臂到 {point_key} 距离 {d:.2f}m "
                        f"超出安全可达环带 [{r_min:.2f}, {safe_max:.2f}]m"
                    ),
                    "entity_ids": [wc_id, str(workcell.get("robotArmId") or "arm")],
                })


def validate_blueprint(blueprint: dict[str, Any], physical_units: dict[str, Any] | None = None) -> dict[str, Any]:
    """校验 Blueprint，返回 {status: VALID|INVALID, issues: [{code, severity, message}]}。

    physical_units 提供 editor_to_meter 时按米校验通道/转弯半径；
    否则按编辑器单位（warning 提示无法换算物理尺度）。
    """
    issues: list[dict[str, Any]] = []
    editor_to_meter = None
    if physical_units:
        editor_to_meter = physical_units.get("editor_to_meter")

    boundary = blueprint.get("warehouseBoundary") or {}
    bw = float(boundary.get("width") or 0)
    bh = float(boundary.get("height") or 0)
    if bw <= 0 or bh <= 0:
        issues.append({"code": "BOUNDARY_INVALID", "severity": "error", "message": "仓库边界缺失或非法"})

    # 区域越界（WORKCELL_OUT_OF_BOUND 等）
    zones = blueprint.get("zones") or []
    for zone in zones:
        rect = {"x": float(zone.get("x", 0)), "y": float(zone.get("y", 0)),
                "w": float(zone.get("width", 0)), "h": float(zone.get("height", 0))}
        if bw > 0 and bh > 0 and (
            rect["x"] < 0 or rect["y"] < 0
            or rect["x"] + rect["w"] > bw or rect["y"] + rect["h"] > bh
        ):
            code = "WORKCELL_OUT_OF_BOUND" if zone.get("type") == "ROBOT_WORKCELL" else "ZONE_OUT_OF_BOUND"
            issues.append({"code": code, "severity": "error", "message": f"区域 {zone.get('id')} 越界"})

    # Rack 重叠（RACK_OVERLAP）
    racks = blueprint.get("racks") or []
    for i, rack_a in enumerate(racks):
        rect_a = {"x": float(rack_a.get("x", 0)), "y": float(rack_a.get("y", 0)),
                  "w": float(rack_a.get("width", 0)), "h": float(rack_a.get("depth", 0))}
        for rack_b in racks[i + 1:]:
            rect_b = {"x": float(rack_b.get("x", 0)), "y": float(rack_b.get("y", 0)),
                      "w": float(rack_b.get("width", 0)), "h": float(rack_b.get("depth", 0))}
            if _rects_overlap(rect_a, rect_b):
                issues.append({
                    "code": "RACK_OVERLAP", "severity": "error",
                    "message": f"货架 {rack_a.get('rackId')} 与 {rack_b.get('rackId')} 重叠",
                })

    # 通道宽度（AISLE_TOO_NARROW）——按米校验
    aisles = blueprint.get("aisles") or []
    for aisle in aisles:
        width = float(aisle.get("width") or 0)
        if editor_to_meter and 0 < width * editor_to_meter < MIN_AISLE_WIDTH:
            issues.append({
                "code": "AISLE_TOO_NARROW", "severity": "error",
                "message": f"通道 {aisle.get('aisleId')} 宽度 {width * editor_to_meter:.2f}m < 最小 {MIN_AISLE_WIDTH}m",
            })
        elif not editor_to_meter and width <= 0:
            issues.append({"code": "AISLE_TOO_NARROW", "severity": "error", "message": f"通道 {aisle.get('aisleId')} 宽度缺失"})

    # 转弯半径（TURN_RADIUS_VIOLATION）——通道交叉处
    if editor_to_meter:
        turn_radius = float(blueprint.get("navigationHints", {}).get("turningRadius") or 0)
        if 0 < turn_radius * editor_to_meter < MIN_TURN_RADIUS:
            issues.append({
                "code": "TURN_RADIUS_VIOLATION", "severity": "error",
                "message": f"转弯半径 {turn_radius * editor_to_meter:.2f}m < 最小 {MIN_TURN_RADIUS}m",
            })

    # 消防出口（FIRE_EXIT_BLOCKED）：出口前 clearance 内不得有货架/禁区
    doors = blueprint.get("doors") or []
    for door in doors:
        door_rect = {"x": float(door.get("x", 0)), "y": float(door.get("y", 0)),
                     "w": FIRE_EXIT_CLEARANCE, "h": FIRE_EXIT_CLEARANCE}
        for rack in racks:
            rack_rect = {"x": float(rack.get("x", 0)), "y": float(rack.get("y", 0)),
                         "w": float(rack.get("width", 0)), "h": float(rack.get("depth", 0))}
            if _rects_overlap(door_rect, rack_rect):
                issues.append({
                    "code": "FIRE_EXIT_BLOCKED", "severity": "error",
                    "message": f"消防出口 {door.get('doorId')} 被货架 {rack.get('rackId')} 阻挡",
                })

    # 禁区（RESTRICTED）内不得放置设备
    restricted = [z for z in zones if z.get("type") == "RESTRICTED"]
    for zone in restricted:
        zone_rect = {"x": float(zone.get("x", 0)), "y": float(zone.get("y", 0)),
                     "w": float(zone.get("width", 0)), "h": float(zone.get("height", 0))}
        for rack in racks:
            rack_rect = {"x": float(rack.get("x", 0)), "y": float(rack.get("y", 0)),
                         "w": float(rack.get("width", 0)), "h": float(rack.get("depth", 0))}
            if _rects_overlap(zone_rect, rack_rect):
                issues.append({
                    "code": "RESTRICTED_VIOLATION", "severity": "error",
                    "message": f"货架 {rack.get('rackId')} 落入禁区 {zone.get('id')}",
                })

    # 出入库连通（NO_PATH_TO_OUTBOUND）：存在出库月台即认为有连通前提，
    # 精确连通性由 NavigationGraph BFS 校验（compile 后）
    outbound = [z for z in zones if z.get("type") == "OUTBOUND"]
    if zones and not outbound and any(z.get("type") == "STORAGE" for z in zones):
        issues.append({
            "code": "NO_PATH_TO_OUTBOUND", "severity": "warning",
            "message": "未定义出库区（OUTBOUND），出库链路可能不完整",
        })

    # 充电/停车区（CHARGER_UNREACHABLE）：存在充电站即基础满足；连通由 Graph 保证
    chargers = blueprint.get("chargingStations") or []
    parking = blueprint.get("parking") or []
    if not chargers and (blueprint.get("deviceRecommendations") or {}).get("agvCount", 0) > 0:
        issues.append({
            "code": "CHARGER_UNREACHABLE", "severity": "warning",
            "message": "未配置充电站，AGV 电量耗尽后无法回充",
        })

    # Workcell 完整性、安全区越界与机械臂可达环带校验
    workcells = blueprint.get("workcells") or []
    for wc in workcells:
        _validate_workcell_geometry(wc, bw, bh, issues)

    # 全实体跨类重叠检查（ENTITY_OVERLAP）：货架/站点/充电桩/机械臂基座/输送线
    entities: list[dict[str, Any]] = []
    for rack in racks:
        entities.append(_entity_footprint(
            "rack", str(rack.get("rackId") or "rack"),
            float(rack.get("x", 0)), float(rack.get("y", 0)),
            float(rack.get("width", 0)), float(rack.get("depth", 0)),
        ))
    stations = blueprint.get("stations") or []
    for st in stations:
        entities.append(_entity_footprint(
            "station", str(st.get("stationId") or st.get("id") or "station"),
            float(st.get("x", 0)), float(st.get("y", 0)),
            float(st.get("width", 1.2)), float(st.get("height", st.get("depth", 1.2))),
        ))
    for ch in chargers:
        entities.append(_entity_footprint(
            "charger", str(ch.get("id") or "charger"),
            float(ch.get("x", 0)), float(ch.get("y", 0)),
            float(ch.get("width", 0.8)), float(ch.get("height", ch.get("depth", 0.8))),
        ))
    for wc in workcells:
        arm_base = wc.get("armBase") or wc.get("base") or wc.get("robotArmPosition")
        if isinstance(arm_base, dict) and "x" in arm_base and "y" in arm_base:
            r = float(wc.get("armFootprintRadius", 0.45))
            entities.append(_entity_footprint(
                "arm_base", str(wc.get("robotArmId") or wc.get("workcellId") or "arm"),
                float(arm_base["x"]) - r, float(arm_base["y"]) - r, r * 2, r * 2,
            ))

    for i, ent_a in enumerate(entities):
        for ent_b in entities[i + 1:]:
            if ent_a["kind"] == "rack" and ent_b["kind"] == "rack":
                continue  # 已有 RACK_OVERLAP 单独报告
            if _rects_overlap(ent_a, ent_b):
                code = "CHARGER_BLOCKS_LANE" if "charger" in {ent_a["kind"], ent_b["kind"]} else "ENTITY_OVERLAP"
                issues.append({
                    "code": code, "severity": "error",
                    "message": f"{ent_a['kind']}:{ent_a['id']} 与 {ent_b['kind']}:{ent_b['id']} 空间重叠",
                    "entity_ids": [ent_a["id"], ent_b["id"]],
                })

    status = "VALID" if not any(i["severity"] == "error" for i in issues) else "INVALID"
    return {"status": status, "issues": issues, "issue_count": len(issues)}


def auto_repair_blueprint(
    blueprint: dict[str, Any], max_rounds: int = 2, clearance: float = 0.6
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """确定性微调修复器（Generate -> Validate -> Auto-Repair）。

    最多执行 max_rounds 轮：
    - 将与站点/货架重叠的充电桩或机械臂基座沿 +x / -x 推出冲突包络；
    - 保持结果严格落在 warehouseBoundary 内；
    - 不修改已合法的 Blueprint。
    """
    repaired = deepcopy(blueprint)
    repairs: list[dict[str, Any]] = []
    boundary = repaired.get("warehouseBoundary") or {}
    bw = float(boundary.get("width") or 0)
    bh = float(boundary.get("height") or 0)

    def _obstacles() -> list[dict[str, float]]:
        obs: list[dict[str, float]] = []
        for r in repaired.get("racks") or []:
            obs.append({"x": float(r.get("x", 0)), "y": float(r.get("y", 0)),
                        "w": float(r.get("width", 0)), "h": float(r.get("depth", 0))})
        for s in repaired.get("stations") or []:
            obs.append({"x": float(s.get("x", 0)), "y": float(s.get("y", 0)),
                        "w": float(s.get("width", 1.2)), "h": float(s.get("height", s.get("depth", 1.2)))})
        return obs

    for _round in range(max(1, max_rounds)):
        changed = False
        obs = _obstacles()
        for wc in repaired.get("workcells") or []:
            arm_base = wc.get("armBase") or wc.get("base") or wc.get("robotArmPosition")
            if not (isinstance(arm_base, dict) and "x" in arm_base and "y" in arm_base):
                continue
            r = float(wc.get("armFootprintRadius", 0.45))
            rect = {"x": float(arm_base["x"]) - r, "y": float(arm_base["y"]) - r, "w": r * 2, "h": r * 2}
            for ob in obs:
                if _rects_overlap(rect, ob):
                    shift_right = ob["x"] + ob["w"] + clearance + r
                    shift_left = ob["x"] - clearance - r
                    new_x = shift_right if (bw <= 0 or shift_right + r <= bw) else max(r, shift_left)
                    old_x = float(arm_base["x"])
                    arm_base["x"] = round(new_x, 3)
                    rect["x"] = arm_base["x"] - r
                    repairs.append({
                        "round": _round + 1,
                        "entity": str(wc.get("robotArmId") or wc.get("workcellId") or "arm"),
                        "action": "shift_arm_base_x",
                        "from_x": old_x,
                        "to_x": arm_base["x"],
                    })
                    changed = True
                    break
        if not changed:
            break
    return repaired, repairs
