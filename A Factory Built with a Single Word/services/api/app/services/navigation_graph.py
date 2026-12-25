"""navigation_graph.py — 服务端唯一路网（P0-5/P0-6）

职责：
1. build_navigation_graph(scenario_data) — 从编辑器组件（货架/工位/充电站/月台）重建
   网格路网（节点 + 边 + 车道方向 + 障碍物），保存进 Scenario.navigation_graph。
2. validate_navigation_graph(graph, scenario_data) — 连通性/可达性/单向合法性校验。
3. editor_to_meter(scenario_data, profile) — 物理尺度转换系数（P0-6）。

前端车道渲染与后端 A* 都消费此图，不再各自推导。
"""

from __future__ import annotations

from typing import Any


def _components(scenario_data: dict[str, Any]) -> list[dict[str, Any]]:
    data = scenario_data.get("data") or scenario_data
    comps = data.get("components") or data.get("canvas", {}).get("components") or []
    if isinstance(comps, dict):  # id → component 映射兜底
        comps = list(comps.values())
    return [c for c in comps if isinstance(c, dict)]


def _bounds(scenario_data: dict[str, Any]) -> tuple[float, float]:
    data = scenario_data.get("data") or scenario_data
    canvas = data.get("canvas") or data.get("settings") or {}
    width = float(canvas.get("width") or data.get("width") or 1200)
    height = float(canvas.get("height") or data.get("height") or 800)
    return max(120.0, width), max(120.0, height)


def _comp_rect(comp: dict[str, Any]) -> tuple[float, float, float, float]:
    x = float(comp.get("x", 0))
    y = float(comp.get("y", 0))
    w = max(1.0, float(comp.get("width") or 0))
    h = max(1.0, float(comp.get("height") or 0))
    return x, y, w, h


def _rects_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay)


def build_navigation_graph(
    scenario_data: dict[str, Any], grid_size: float = 40.0, clearance: float = 26.0
) -> dict[str, Any]:
    """编辑器组件 → 服务端网格路网（唯一事实源）。

    节点：网格点（沿无障碍通道）+ 工位/充电站/月台停车节点。
    边：相邻网格点间双向连接；沿货架列间通道自动形成单向主干道（方向写入边本身）。
    障碍物：货架、工位、充电站矩形（A* 绕行，但目标节点本身可达）。
    """
    width, height = _bounds(scenario_data)
    comps = _components(scenario_data)

    obstacles: list[dict[str, Any]] = []
    berth_nodes: dict[str, dict[str, Any]] = {}  # role → {id, x, y}
    for comp in comps:
        ctype = str(comp.get("type") or "")
        rect = _comp_rect(comp)
        props = comp.get("properties") or {}
        if ctype in {"shelf", "rack", "station", "charger", "conveyor", "arm"}:
            obstacles.append(
                {"x": rect[0], "y": rect[1], "w": rect[2], "h": rect[3], "id": comp.get("id") or ctype}
            )
        if ctype in {"station", "charger"}:
            role = str(props.get("station_type") or props.get("role") or ctype)
            berth_nodes.setdefault(role, {"id": comp.get("id") or f"{ctype}-{len(berth_nodes)}", "x": rect[0] + rect[2] / 2, "y": rect[1] + rect[3] / 2})

    # 网格节点（避开障碍物矩形）
    nodes: list[dict[str, Any]] = []
    node_ids: dict[tuple[float, float], str] = {}
    index = 0
    step_x = grid_size
    step_y = grid_size
    # 货架列之间的通道：根据障碍物列分布生成垂直通道网格
    x = grid_size / 2
    while x < width - grid_size / 2:
        y = grid_size / 2
        while y < height - grid_size / 2:
            point_rect = (x - clearance / 2, y - clearance / 2, clearance, clearance)
            if not any(_rects_overlap(point_rect, (o["x"], o["y"], o["w"], o["h"])) for o in obstacles):
                node_id = f"N{index:03d}"
                nodes.append({"id": node_id, "x": round(x, 1), "y": round(y, 1), "kind": "intersection"})
                node_ids[(round(x, 1), round(y, 1))] = node_id
                index += 1
            y += step_y
        x += step_x
    # 边：相邻网格节点（水平/垂直；去掉对角边避免障碍物角点穿越）
    edges: list[dict[str, Any]] = []
    by_pos: dict[tuple[float, float], str] = {}
    for node in nodes:
        by_pos[(node["x"], node["y"])] = node["id"]
    positions = sorted(by_pos.keys())
    edge_id = 0
    for (x1, y1) in positions:
        for dx, dy in ((grid_size, 0), (0, grid_size)):
            neighbor = (x1 + dx, y1 + dy)
            if neighbor in by_pos:
                edges.append(
                    {
                        "id": f"E{edge_id:03d}",
                        "from": by_pos[(x1, y1)],
                        "to": by_pos[neighbor],
                        "direction": "two_way",  # 垂直/水平连接边先双向；主干道方向在下方 lanes 覆盖
                        "length": round(max(dx, dy), 1),
                    }
                )
                edge_id += 1

    # 停车节点：工位/充电站/月台（从网格找最近可达节点）
    berths: list[dict[str, Any]] = []
    for role, item in berth_nodes.items():
        nearest = min(nodes, key=lambda n: abs(n["x"] - item["x"]) + abs(n["y"] - item["y"])) if nodes else None
        if nearest:
            berths.append(
                {
                    "id": item["id"],
                    "role": role,
                    "node": nearest["id"],
                    "x": item["x"],
                    "y": item["y"],
                }
            )

    # 主干道单向化（P0-6）：纵向列内边按 lane_direction 覆盖为 one_way（+y/-y 交替），
    # 约束写入 edge 本身而非仅 lane 标签；水平连接边保持双向以便换道。
    # 方向定义：+y = 网格 y 增大方向；-y = y 减小方向。
    columns: dict[float, list[str]] = {}
    for node in nodes:
        columns.setdefault(node["x"], []).append(node["id"])
    col_positions = sorted(columns.keys())
    edges_by_id = {e["id"]: e for e in edges}
    lanes: list[dict[str, Any]] = []
    node_pos: dict[str, tuple[float, float]] = {n["id"]: (n["x"], n["y"]) for n in nodes}
    for lane_index, col_x in enumerate(col_positions):
        ids = columns[col_x]
        if len(ids) < 2:
            continue
        ordered = sorted(ids, key=lambda nid: node_pos[nid][1])
        direction = "+y" if lane_index % 2 == 0 else "-y"
        lane_edge_ids: list[str] = []
        for i in range(len(ordered) - 1):
            a, b = ordered[i], ordered[i + 1]
            if direction == "+y":
                frm, to = a, b
            else:
                frm, to = b, a
            edge = next(
                (e for e in edges if {e["from"], e["to"]} == {a, b}), None
            )
            if edge:
                edge["from"] = frm
                edge["to"] = to
                edge["direction"] = "one_way"
                lane_edge_ids.append(edge["id"])
        lanes.append(
            {
                "id": f"L{lane_index:02d}",
                "nodes": ordered,
                "edges": lane_edge_ids,
                "direction": direction,
            }
        )

    graph_hash = _graph_fingerprint(nodes, edges, lanes)
    return {
        "width": width,
        "height": height,
        "grid_size": grid_size,
        "clearance": clearance,
        "nodes": nodes,
        "edges": edges,
        "lanes": lanes,
        "berths": berths,
        "obstacles": obstacles,
        "graph_hash": graph_hash,
    }


def _graph_fingerprint(nodes: list[dict[str, Any]], edges: list[dict[str, Any]], lanes: list[dict[str, Any]]) -> str:
    """图指纹（P1-16）：节点/边/车道序列化哈希，作为 NavigationGraphVersion 标识。"""
    import hashlib
    import json

    payload = json.dumps(
        {
            "nodes": sorted((n.get("id"), n.get("x"), n.get("y")) for n in nodes),
            "edges": sorted((e.get("from"), e.get("to"), e.get("direction")) for e in edges),
            "lanes": sorted((l.get("id"), l.get("direction"), l.get("edges") or []) for l in lanes),
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def _reachable_nodes(graph: dict[str, Any], start: str, reverse: bool = False) -> set[str]:
    adjacency: dict[str, list[str]] = {}
    for edge in graph.get("edges", []):
        frm, to = (edge["to"], edge["from"]) if reverse else (edge["from"], edge["to"])
        adjacency.setdefault(frm, []).append(to)
        if edge.get("direction") == "two_way":
            adjacency.setdefault(to, []).append(frm)
    visited: set[str] = set()
    stack = [start]
    while stack:
        current = stack.pop()
        if current in visited:
            continue
        visited.add(current)
        stack.extend(adjacency.get(current, []))
    return visited


def _strongly_connected_from(graph: dict[str, Any], start: str) -> set[str]:
    """返回与 start 双向可达（顺着有向边既能到达、也能返回）的强连通节点集。"""
    return _reachable_nodes(graph, start, reverse=False) & _reachable_nodes(graph, start, reverse=True)


def validate_navigation_graph(graph: dict[str, Any]) -> dict[str, Any]:
    """连通性/可达性校验（P1-16 服务端版 + 强连通 SCC 校验）：

    - 图中至少有一个节点
    - 所有停车节点（工位/充电站）必须既能到达也能返回（强连通，防单行道死胡同）
    - 单向车道首尾均落在图中
    """
    issues: list[dict[str, str]] = []
    nodes = graph.get("nodes") or []
    if not nodes:
        issues.append({"severity": "error", "code": "GRAPH_EMPTY", "message": "路网为空：场景中没有可通行通道"})
        return {"status": "invalid", "issues": issues}

    anchor = nodes[0]["id"]
    reachable = _reachable_nodes(graph, anchor)
    scc = _strongly_connected_from(graph, anchor)
    berths = graph.get("berths") or []
    if berths and berths[0].get("node"):
        anchor = berths[0]["node"]
        reachable = _reachable_nodes(graph, anchor)
        scc = _strongly_connected_from(graph, anchor)
    unreachable = [b for b in berths if b["node"] not in reachable]
    if unreachable:
        issues.append(
            {
                "severity": "error",
                "code": "NAVIGATION_GRAPH_DISCONNECTED",
                "message": f"{len(unreachable)} 个作业点不可达（如 {unreachable[0]['role']}）",
            }
        )
    one_way_trapped = [b for b in berths if b["node"] in reachable and b["node"] not in scc]
    if one_way_trapped:
        issues.append(
            {
                "severity": "error",
                "code": "NAVIGATION_GRAPH_SCC_FAILED",
                "message": f"{len(one_way_trapped)} 个作业点存在单向死胡同，无法沿有向边返回（如 {one_way_trapped[0]['role']}）",
            }
        )
    for lane in graph.get("lanes") or []:
        lane_nodes = lane.get("nodes") or []
        if lane_nodes and any(nid not in node_ids(nodes) for nid in lane_nodes):
            issues.append(
                {"severity": "warning", "code": "LANE_OUT_OF_GRAPH", "message": f"车道 {lane.get('id')} 存在图外节点"}
            )
        if not lane.get("edges"):
            issues.append(
                {"severity": "warning", "code": "LANE_EMPTY_EDGES", "message": f"车道 {lane.get('id')} 未生成单向边（单向约束未写入）"}
            )
    one_way = [e for e in graph.get("edges", []) if e.get("direction") == "one_way"]
    two_way = [e for e in graph.get("edges", []) if e.get("direction") == "two_way"]
    if not one_way:
        issues.append({"severity": "warning", "code": "NO_ONE_WAY_EDGES", "message": "路网中不存在单向边：宣称的单向车道未生效"})
    if graph.get("edges") and not two_way:
        issues.append({"severity": "warning", "code": "NO_TWO_WAY_EDGES", "message": "路网中不存在双向边，可能造成单行道死锁"})
    return {
        "status": "invalid" if any(i["severity"] == "error" for i in issues) else ("warning" if issues else "valid"),
        "issues": issues,
        "scc_size": len(scc),
        "total_nodes": len(nodes),
    }


def node_ids(nodes: list[dict[str, Any]]) -> set[str]:
    return {n["id"] for n in nodes}


def editor_to_meter(
    scenario_data: dict[str, Any], physical: dict[str, Any] | None = None
) -> dict[str, Any]:
    """物理尺度转换（P0-6）：用户提供真实长宽时计算 editor_to_meter。

    未提供时返回 null 系数 + 风险提示（诚实标注比例失真，不假装精确）。
    """
    physical = physical or {}
    width, height = _bounds(scenario_data)
    length_m = physical.get("length_m")
    width_m = physical.get("width_m")
    if length_m and width_m:
        return {
            "editor_to_meter": round(min(length_m / width, width_m / height), 4),
            "unit": "meter",
            "length_m": float(length_m),
            "width_m": float(width_m),
            "derived": True,
        }
    return {
        "editor_to_meter": None,
        "unit": "editor_unit",
        "note": "未提供仓库真实长宽，无法换算物理尺度；AGV 速度/距离/能耗为相对值",
        "derived": False,
    }
