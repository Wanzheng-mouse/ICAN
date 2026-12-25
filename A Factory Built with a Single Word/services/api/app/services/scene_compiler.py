"""scene_compiler.py — WarehouseSceneCompiler + NavigationGraphCompiler（Phase C5/C6）

确定性编译：Approved WarehouseBlueprintVersion → SceneModel（含 navigationGraph）。
同 blueprint_hash 重复编译结果一致（方案一百一十一）。
AI 不生成 Three 代码；坐标/碰撞/布局/实体 ID 全部由 Compiler 生成（方案三十~三十一）。
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

from app.services.blueprint_validator import auto_repair_blueprint, blueprint_hash, validate_blueprint
from app.services.navigation_graph import validate_navigation_graph


def _compile_workcell(wc: dict[str, Any], index: int) -> dict[str, Any]:
    """将 Workcell 编译为刚体工作单元（包含臂基座、交接点、朝向角）。"""
    dock = wc.get("dockPoint") or {"x": 0.0, "y": 0.0}
    dock_x = float(dock.get("x", 0.0))
    dock_y = float(dock.get("y", 0.0))
    arm_base = wc.get("armBase") or wc.get("base") or wc.get("robotArmPosition")
    if not isinstance(arm_base, dict) or "x" not in arm_base or "y" not in arm_base:
        # 默认沿 dock 点 +1.2m 偏移放置基座，落在各类机械臂安全可达环带内
        arm_base = {"x": round(dock_x + 1.2, 2), "y": round(dock_y, 2)}
    else:
        arm_base = {"x": round(float(arm_base["x"]), 2), "y": round(float(arm_base["y"]), 2)}

    conv_pt = wc.get("conveyorPoint")
    if not isinstance(conv_pt, dict) or "x" not in conv_pt or "y" not in conv_pt:
        conv_pt = {"x": round(arm_base["x"] + 1.2, 2), "y": round(arm_base["y"], 2)}
    else:
        conv_pt = {"x": round(float(conv_pt["x"]), 2), "y": round(float(conv_pt["y"]), 2)}

    pick_angle = math.atan2(dock_y - arm_base["y"], dock_x - arm_base["x"])
    place_angle = math.atan2(conv_pt["y"] - arm_base["y"], conv_pt["x"] - arm_base["x"])
    return {
        "workcellId": wc.get("workcellId") or f"WC-{index + 1:02d}",
        "robotArmId": wc.get("robotArmId") or f"ARM-{index + 1:02d}",
        "armType": str(wc.get("armType") or wc.get("robotArmType") or "industrial"),
        "armBase": arm_base,
        "waitPoint": wc.get("waitPoint"),
        "dockPoint": dock,
        "conveyorPoint": conv_pt,
        "exitPoint": wc.get("exitPoint"),
        "safetyZone": wc.get("safetyZone"),
        "conveyorId": wc.get("conveyorId"),
        "capacity": int(wc.get("capacity") or 1),
        "facingAngle": round(pick_angle, 4),
        "transferAngle": round(place_angle, 4),
    }


def compile_scene_model(
    blueprint: dict[str, Any],
    physical_units: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Blueprint → SceneModel（确定性，无随机）。

    输出结构（方案三十二）：sceneId/physicalScale/bounds/zones/racks/rackSlots/
    stations/workcells/devices/buffers/navigationGraph/renderConfig/sceneHash/validation/repairs。
    """
    blueprint, repairs = auto_repair_blueprint(blueprint, max_rounds=2)
    validation = validate_blueprint(blueprint, physical_units=physical_units)

    boundary = blueprint.get("warehouseBoundary") or {}
    width = float(boundary.get("width") or 100)
    height = float(boundary.get("height") or 60)
    editor_to_meter = (physical_units or {}).get("editor_to_meter")

    zones = []
    for zone in blueprint.get("zones") or []:
        zones.append({
            "zoneId": zone.get("id"),
            "type": zone.get("type"),
            "x": float(zone.get("x", 0)),
            "y": float(zone.get("y", 0)),
            "width": float(zone.get("width", 0)),
            "height": float(zone.get("height", 0)),
        })

    racks = []
    rack_slots = []
    for rack in blueprint.get("racks") or []:
        level_count = int(rack.get("levels") or 3)
        slots_per_level = int(rack.get("slotsPerLevel") or 10)
        capacity = level_count * slots_per_level
        racks.append({
            "rackId": rack.get("rackId"),
            "zoneId": rack.get("zoneId"),
            "x": float(rack.get("x", 0)),
            "y": float(rack.get("y", 0)),
            "width": float(rack.get("width", 0)),
            "depth": float(rack.get("depth", 0)),
            "height": float(rack.get("height", 0)),
            "levels": level_count,
            "slotsPerLevel": slots_per_level,
            "capacity": capacity,
        })
        for level in range(level_count):
            for slot in range(slots_per_level):
                rack_slots.append({
                    "slotId": f"{rack.get('rackId')}-{level + 1}-{slot + 1}",
                    "rackId": rack.get("rackId"),
                    "level": level + 1,
                    "slot": slot + 1,
                    "quantity": 0,
                    "cargo_ids": [],
                })

    stations = [
        {
            "stationId": s.get("stationId"),
            "role": s.get("role"),
            "x": float(s.get("x", 0)),
            "y": float(s.get("y", 0)),
        }
        for s in blueprint.get("stations") or []
    ]
    workcells = [
        _compile_workcell(wc, idx)
        for idx, wc in enumerate(blueprint.get("workcells") or [])
    ]
    devices = {
        "agvCount": int((blueprint.get("deviceRecommendations") or {}).get("agvCount") or 0),
        "robotArmCount": int((blueprint.get("deviceRecommendations") or {}).get("robotArmCount") or 0),
        "chargingStations": [
            {"id": c.get("id"), "x": float(c.get("x", 0)), "y": float(c.get("y", 0))}
            for c in blueprint.get("chargingStations") or []
        ],
        "parking": blueprint.get("parking") or [],
        "maintenance": blueprint.get("maintenance") or [],
    }

    # NavigationGraph 编译（方案三十四）：节点 = 网格（避开禁区），边 = 通道方向
    graph = _compile_navigation_graph(blueprint, width, height)

    scene_hash = hashlib.sha256(
        json.dumps(
            {"boundary": boundary, "racks": racks, "zones": zones, "workcells": workcells, "graph_hash": graph.get("graph_hash")},
            ensure_ascii=False,
            sort_keys=True,
        ).encode()
    ).hexdigest()[:16]

    return {
        "sceneId": f"SCENE-{scene_hash}",
        "physicalScale": {
            "unit": "meter" if editor_to_meter else "editor_unit",
            "editor_to_meter": editor_to_meter,
        },
        "bounds": {"width": width, "height": height},
        "zones": zones,
        "racks": racks,
        "rackSlots": rack_slots,
        "stations": stations,
        "workcells": workcells,
        "devices": devices,
        "buffers": blueprint.get("buffers") or [],
        "navigationGraph": graph,
        "renderConfig": {"showZones": True, "showSafetyZones": True, "showRoutes": True},
        "validation": validation,
        "repairs": repairs,
        "sceneHash": scene_hash,
    }


def _compile_navigation_graph(
    blueprint: dict[str, Any], width: float, height: float, grid_size: float = 8.0
) -> dict[str, Any]:
    """Blueprint → NavigationGraph（方案三十四/三十五）。

    节点：网格点（避开 RESTRICTED 区与货架包络）。
    边：相邻节点；沿 aisle ONE_WAY 方向生成单向边，TWO_WAY 双向。
    属性：direction/length/speedLimit/capacity/clearance/turnPenalty/zoneType。
    """
    restricted_rects = [
        (float(z.get("x", 0)), float(z.get("y", 0)), float(z.get("width", 0)), float(z.get("height", 0)))
        for z in blueprint.get("zones") or []
        if z.get("type") == "RESTRICTED"
    ]
    rack_rects = [
        (float(r.get("x", 0)), float(r.get("y", 0)), float(r.get("width", 0)), float(r.get("depth", 0)))
        for r in blueprint.get("racks") or []
    ]

    def blocked(px: float, py: float, clearance: float = 1.0) -> bool:
        for rx, ry, rw, rh in restricted_rects + rack_rects:
            if rx - clearance < px < rx + rw + clearance and ry - clearance < py < ry + rh + clearance:
                return True
        return False

    nodes: list[dict[str, Any]] = []
    node_index = 0
    x = grid_size / 2
    while x < width:
        y = grid_size / 2
        while y < height:
            if not blocked(x, y):
                nodes.append({"id": f"N{node_index:03d}", "x": round(x, 2), "y": round(y, 2), "zoneType": "AISLE"})
                node_index += 1
            y += grid_size
        x += grid_size

    node_by_pos = {(round(n["x"], 2), round(n["y"], 2)): n["id"] for n in nodes}
    positions = sorted(node_by_pos.keys())
    edges: list[dict[str, Any]] = []
    edge_index = 0
    for (x1, y1) in positions:
        for dx, dy in ((grid_size, 0), (0, grid_size)):
            neighbor = (round(x1 + dx, 2), round(y1 + dy, 2))
            if neighbor in node_by_pos:
                edges.append({
                    "id": f"E{edge_index:03d}",
                    "from": node_by_pos[(x1, y1)],
                    "to": node_by_pos[neighbor],
                    "direction": "two_way",
                    "length": round(max(dx, dy), 2),
                    "speedLimit": 1.5,
                    "capacity": 3,
                    "clearance": 0.8,
                    "turnPenalty": 0.5,
                    "zoneType": "AISLE",
                })
                edge_index += 1

    # 单向通道（方案三十四/一百一十二）：aisle direction=ONE_WAY 的行/列单向化
    aisles = blueprint.get("aisles") or []
    one_way_columns: dict[float, str] = {}
    one_way_rows: dict[float, str] = {}
    for aisle in aisles:
        if aisle.get("direction") == "ONE_WAY":
            frm = aisle.get("from") or [0, 0]
            to = aisle.get("to") or [0, 0]
            fx, fy = float(frm[0]), float(frm[1])
            tx, ty = float(to[0]), float(to[1])
            if abs(fx - tx) < 1e-6:  # 纵向通道 → 列
                col = round(fx / grid_size) * grid_size + grid_size / 2
                one_way_columns.setdefault(col, "+y" if ty > fy else "-y")
            elif abs(fy - ty) < 1e-6:  # 横向通道 → 行
                row = round(fy / grid_size) * grid_size + grid_size / 2
                one_way_rows.setdefault(row, "+x" if tx > fx else "-x")
    for edge in list(edges):
        f_node = next((n for n in nodes if n["id"] == edge["from"]), None)
        t_node = next((n for n in nodes if n["id"] == edge["to"]), None)
        if not f_node or not t_node:
            continue
        fx, fy, tx, ty = f_node["x"], f_node["y"], t_node["x"], t_node["y"]
        if abs(fx - tx) < 1e-6:  # 纵向边
            col = round(fx / grid_size) * grid_size + grid_size / 2
            direction = one_way_columns.get(col)
            if direction:
                if (direction == "+y" and ty > fy) or (direction == "-y" and ty < fy):
                    edge["direction"] = "one_way"
                else:
                    edges.remove(edge)
        elif abs(fy - ty) < 1e-6:  # 横向边
            row = round(fy / grid_size) * grid_size + grid_size / 2
            direction = one_way_rows.get(row)
            if direction:
                if (direction == "+x" and tx > fx) or (direction == "-x" and tx < fx):
                    edge["direction"] = "one_way"
                else:
                    edges.remove(edge)

    graph_hash = hashlib.sha256(
        json.dumps({"nodes": nodes, "edges": edges}, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()[:16]

    graph = {
        "nodes": nodes,
        "edges": edges,
        "grid_size": grid_size,
        "graph_hash": graph_hash,
        "validation": None,
    }
    graph["validation"] = validate_navigation_graph(graph)
    return graph
