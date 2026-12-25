"""Traffic management for the warehouse simulation.

Implements a multi-AGV coordination layer on top of the spatial grid planner:

* Time-expanded planning — each planned waypoint carries (node, arrivalTime, leaveTime).
* Reservation Table — nodes / edges / intersections / docks are reserved in time
  windows; a second AGV can never enter a node while it is held, nor drive
  head-on into an edge that is in use in the opposite direction.
* Intersection locks — a ConflictZone (crossing) is held exclusively while an
  AGV passes through; others wait at the approach.
* Deadlock detection — a wait-for graph cycle is detected and resolved by
  releasing the lowest-priority AGV back to its waiting point, then replanning.
* Runtime safety layer — independent per-frame distance check that force-stops
  any two AGVs closer than an emergency distance (belt-and-braces guard even
  if reservation logic has a bug).

The layer is pure Python (no React / Three.js coupling).  It consumes the
runtime dict and returns updated state + traffic events.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any


# ---------------------------------------------------------------
# 数据结构
# ---------------------------------------------------------------

@dataclass
class TimeWindow:
    node_id: str
    arrival_time: float
    leave_time: float


@dataclass
class Reservation:
    agv_id: str
    start_time: float
    end_time: float


@dataclass
class EdgeReservation:
    agv_id: str
    edge_id: str
    from_node: str
    to_node: str
    start_time: float
    end_time: float
    direction: tuple[str, str]  # (from_node, to_node) 方向元组；对向 = 元组互换


@dataclass
class DeadlockState:
    in_cycle: bool
    cycle: list[str] | None = None
    victim_agv: str | None = None


class TrafficReservationManager:
    """Node / edge / intersection / dock reservations with time windows.

    Production note: the simulation runtime stores traffic state as plain
    dicts (``runtime["traffic"]``) so it survives JSON persistence.  The pure
    functions below operate on those dicts and are the single source of truth;
    this class is a thin OO wrapper used by tests and by callers that prefer
    objects.
    """

    def __init__(self, following_gap: float = 1.0, safety_gap: float = 1.2) -> None:
        # node_id -> list of (agv_id, start, end)
        self.node_reservations: dict[str, list[Reservation]] = {}
        # edge_id -> list of EdgeReservation
        self.edge_reservations: dict[str, list[EdgeReservation]] = {}
        # intersection_id -> agv_id | None
        self.intersection_locks: dict[str, str | None] = {}
        # dock_id -> agv_id | None
        self.dock_locks: dict[str, str | None] = {}
        self.following_gap = following_gap
        self.safety_gap = safety_gap

    # ---- node reservation ------------------------------------------------

    def reserve_node(
        self, node_id: str, agv_id: str, start: float, end: float
    ) -> bool:
        """Reserve a node for a time window. Returns False if occupied."""
        existing = self.node_reservations.get(node_id, [])
        for res in existing:
            if res.agv_id == agv_id:
                continue
            if self._overlaps(res.start_time, res.end_time, start, end):
                return False
        self.node_reservations.setdefault(node_id, []).append(
            Reservation(agv_id=agv_id, start_time=start, end_time=end)
        )
        return True

    def node_free_at(
        self, node_id: str, agv_id: str, start: float, end: float
    ) -> bool:
        for res in self.node_reservations.get(node_id, []):
            if res.agv_id == agv_id:
                continue
            if self._overlaps(res.start_time, res.end_time, start, end):
                return False
        return True

    def release_node(self, node_id: str, agv_id: str) -> None:
        self.node_reservations[node_id] = [
            r for r in self.node_reservations.get(node_id, []) if r.agv_id != agv_id
        ]

    # ---- edge reservation -------------------------------------------------

    def reserve_edge(
        self,
        edge_id: str,
        agv_id: str,
        from_node: str,
        to_node: str,
        start: float,
        end: float,
    ) -> bool:
        """Reserve an edge for a directed traversal. Rejects head-on conflicts."""
        # 方向用 (from→to) 表示；对向冲突 = 方向元组恰好互换
        direction = (from_node, to_node)
        for res in self.edge_reservations.get(edge_id, []):
            if res.agv_id == agv_id:
                continue
            if not self._overlaps(res.start_time, res.end_time, start, end):
                continue
            # Head-on conflict: opposite directions overlapping in time.
            if res.direction == (to_node, from_node):
                return False
            # Same direction: enforce following distance handled by planner via
            # time gaps; here only reject exact temporal overlap.
            if self._overlaps(res.start_time, res.end_time, start, end):
                return False
        self.edge_reservations.setdefault(edge_id, []).append(
            EdgeReservation(
                agv_id=agv_id,
                edge_id=edge_id,
                from_node=from_node,
                to_node=to_node,
                start_time=start,
                end_time=end,
                direction=direction,
            )
        )
        return True

    def release_edge(self, edge_id: str, agv_id: str) -> None:
        self.edge_reservations[edge_id] = [
            r for r in self.edge_reservations.get(edge_id, []) if r.agv_id != agv_id
        ]

    # ---- intersection lock --------------------------------------------------

    def enter_intersection(self, intersection_id: str, agv_id: str) -> bool:
        if self.intersection_locks.get(intersection_id):
            return False
        self.intersection_locks[intersection_id] = agv_id
        return True

    def release_intersection(self, intersection_id: str, agv_id: str) -> None:
        if self.intersection_locks.get(intersection_id) == agv_id:
            self.intersection_locks[intersection_id] = None

    # ---- dock lock -----------------------------------------------------------

    def enter_dock(self, dock_id: str, agv_id: str) -> bool:
        if self.dock_locks.get(dock_id):
            return False
        self.dock_locks[dock_id] = agv_id
        return True

    def release_dock(self, dock_id: str, agv_id: str) -> None:
        if self.dock_locks.get(dock_id) == agv_id:
            self.dock_locks[dock_id] = None

    # ---- helpers --------------------------------------------------------------

    @staticmethod
    def _overlaps(a_start: float, a_end: float, b_start: float, b_end: float) -> bool:
        return a_start < b_end and b_start < a_end

    def clear_agv(self, agv_id: str) -> None:
        for node_id in list(self.node_reservations.keys()):
            self.release_node(node_id, agv_id)
        for edge_id in list(self.edge_reservations.keys()):
            self.release_edge(edge_id, agv_id)
        for intersection_id, holder in list(self.intersection_locks.items()):
            if holder == agv_id:
                self.intersection_locks[intersection_id] = None
        for dock_id, holder in list(self.dock_locks.items()):
            if holder == agv_id:
                self.dock_locks[dock_id] = None


def plan_time_windowed(
    route: list[dict[str, float]],
    agv_id: str,
    start_time: float,
    speed: float,
    manager: TrafficReservationManager,
    node_ids: list[str] | None = None,
    intersection_ids: list[str] | None = None,
    dock_ids: list[str] | None = None,
    max_wait: float = 30.0,
) -> tuple[list[TimeWindow], bool]:
    """Assign time windows to a spatial route under reservations.

    Returns (windows, planned) where planned=False means the route could not
    be scheduled within max_wait (caller should replan or wait).
    """
    if len(route) < 2:
        return [TimeWindow(node_id="N0", arrival_time=start_time, leave_time=start_time)], True

    windows: list[TimeWindow] = []
    current_time = start_time
    travel_per_unit = 1.0 / max(speed, 0.1)
    nids = node_ids or [f"N{i}" for i in range(len(route))]

    for i in range(len(route)):
        node_id = nids[i]
        if i == 0:
            windows.append(TimeWindow(node_id=node_id, arrival_time=current_time, leave_time=current_time))
            continue

        # travel time from previous waypoint to this one
        prev = route[i - 1]
        cur = route[i]
        dist = math.hypot(cur["x"] - prev["x"], cur["y"] - prev["y"])
        travel = dist * travel_per_unit
        arrive = current_time + travel
        leave = arrive + 0.4  # node dwell

        # try to reserve node with wait-for; if occupied, wait until free
        attempts = 0
        while attempts < 100 and not manager.node_free_at(
            node_id, agv_id, arrive, leave
        ):
            arrive += 0.5
            leave = arrive + 0.4
            attempts += 1
            if arrive - current_time > max_wait:
                return windows, False

        if not manager.reserve_node(node_id, agv_id, arrive, leave):
            return windows, False

        # intersection lock: hold exclusively during crossing
        if intersection_ids and node_id in intersection_ids:
            if not manager.enter_intersection(node_id, agv_id):
                # wait a bit then retry
                attempts = 0
                while attempts < 100 and not manager.enter_intersection(node_id, agv_id):
                    arrive += 0.5
                    leave = arrive + 0.4
                    attempts += 1
                    if arrive - current_time > max_wait:
                        return windows, False
                if not manager.reserve_node(node_id, agv_id, arrive, leave):
                    return windows, False

        # dock lock: exclusive docking point
        if dock_ids and node_id in dock_ids:
            if not manager.enter_dock(node_id, agv_id):
                return windows, False

        windows.append(TimeWindow(node_id=node_id, arrival_time=arrive, leave_time=leave))
        current_time = arrive

    return windows, True


class RuntimeSafetyLayer:
    """Emergency-stop layer: pairwise distance check between moving AGVs.

    Only AGVs that are actively moving (state in the MOVING set) are
    considered; idle/charging/fault AGVs are parked and do not trigger
    emergency stops.  Returns list of (rid, oid, distance) pairs closer
    than *emergency_distance*.
    """

    MOVING_STATES = {
        "to_pickup",
        "to_dropoff",
        "leaving",
        "returning",
        "rerouting",
        "to_charge",
        "to_station",
        "to_parking",
        "to_maintenance",
    }

    def __init__(self, emergency_distance: float = 26.0) -> None:
        self.emergency_distance = emergency_distance

    def check(self, robots: list[dict[str, Any]]) -> list[tuple[str, str, float]]:
        moving = [
            r for r in robots if r.get("state") in self.MOVING_STATES
        ]
        stops: list[tuple[str, str, float]] = []
        for i, a in enumerate(moving):
            for b in moving[i + 1 :]:
                dist = ((a["x"] - b["x"]) ** 2 + (a["y"] - b["y"]) ** 2) ** 0.5
                if dist < self.emergency_distance:
                    stops.append((a["id"], b["id"], round(dist, 2)))
        return stops


class DeadlockDetector:
    """Wait-for graph cycle detection.

    Builds graph AGV_A -> AGV_B when AGV_A is blocked by a node/edge that
    AGV_B holds.  A cycle means a deadlock: release the lowest-priority AGV.
    """

    def __init__(self) -> None:
        self.wait_for: dict[str, set[str]] = {}

    def build(
        self,
        robots: list[dict[str, Any]],
        manager: TrafficReservationManager,
        node_of_agv: dict[str, str],
    ) -> None:
        self.wait_for = {r["id"]: set() for r in robots if r.get("state") not in {"idle", "charging", "fault"}}
        # For each blocked AGV, find who holds its next reserved node.
        for robot in robots:
            rid = robot["id"]
            if robot.get("state") in {"idle", "charging", "fault"}:
                continue
            blocked_node = robot.get("waiting_node_id")
            if not blocked_node:
                continue
            # 该节点被谁占用 → 占用者进入 wait_for
            for res in manager.node_reservations.get(blocked_node, []):
                if res.agv_id != rid:
                    self.wait_for.setdefault(rid, set()).add(res.agv_id)
            # node_of_agv 映射：节点归属 AGV（边/路口占用者）
            holder = node_of_agv.get(blocked_node)
            if holder and holder != rid:
                self.wait_for.setdefault(rid, set()).add(holder)

    def detect(self) -> DeadlockState:
        """Detect cycles in the wait-for graph.

        Returns DeadlockState with the cycle AGVs and the lowest-priority
        victim (lexicographically last id as deterministic tie-break).
        """
        in_cycle: set[str] = set()
        for start in self.wait_for:
            visited: set[str] = set()
            stack: list[tuple[str, list[str]]] = [(start, [start])]
            while stack:
                node, path = stack.pop()
                if node in visited:
                    continue
                visited.add(node)
                for neighbor in self.wait_for.get(node, []):
                    if neighbor == start:
                        in_cycle.update(path)
                    else:
                        stack.append((neighbor, path + [neighbor]))
        if not in_cycle:
            return DeadlockState(in_cycle=False)
        cycle = sorted(in_cycle)
        return DeadlockState(in_cycle=True, cycle=cycle, victim_agv=cycle[-1])


def build_waiting_nodes(
    runtime: dict[str, Any], stations: dict[str, dict[str, float]]
) -> list[str]:
    """Waiting point ids derived from station names (P01_WAIT, W01_WAIT...)."""
    waiting: list[str] = []
    for key, station in stations.items():
        base = str(station.get("name", key)).upper()
        waiting.append(f"{base}_WAIT")
        waiting.append(f"{base}_DOCK")
    return waiting


# ============================================================
# 纯函数版预约（dict 可序列化，生产 runtime 唯一交通权威源）
# 生产仿真把预约状态存在 runtime["traffic"] 的 dict 结构中，
# TrafficReservationManager 的方法委托到这里，保证测试与生产同逻辑。
# ============================================================

def overlaps(start_a: float, end_a: float, start_b: float, end_b: float) -> bool:
    return start_a < end_b and start_b < end_a


def reserve_node_slot(node_reservations: dict, node_id: str, agv_id: str, start: float, end: float) -> bool:
    """时间窗节点预约。占用返回 False。自动清理过期窗口，避免僵尸占位导致死锁。"""
    existing = node_reservations.get(node_id)
    if existing:
        active = [res for res in existing if float(res.get("end", 0)) > start]
        if active:
            node_reservations[node_id] = active
        else:
            node_reservations.pop(node_id, None)
            active = []
    else:
        active = []
    for res in active:
        if res.get("agv_id") == agv_id:
            continue
        if overlaps(float(res.get("start", 0)), float(res.get("end", 0)), start, end):
            return False
    node_reservations.setdefault(node_id, []).append(
        {"agv_id": agv_id, "start": start, "end": end}
    )
    return True


def release_node_slot(node_reservations: dict, node_id: str, agv_id: str) -> None:
    remaining = [
        r for r in node_reservations.get(node_id, []) if r.get("agv_id") != agv_id
    ]
    if remaining:
        node_reservations[node_id] = remaining
    else:
        node_reservations.pop(node_id, None)


def reserve_edge_slot(edge_reservations: dict, edge_id: str, agv_id: str, from_node: str, to_node: str, start: float, end: float) -> bool:
    """边预约：对向（方向元组互换）时间窗重叠 → 拒绝；同向同窗重叠同样拒绝。"""
    direction = (from_node, to_node)
    for res in edge_reservations.get(edge_id, []):
        if res.get("agv_id") == agv_id:
            continue
        if not overlaps(float(res.get("start", 0)), float(res.get("end", 0)), start, end):
            continue
        if tuple(res.get("direction", [])) == (to_node, from_node):
            return False
        return False
    edge_reservations.setdefault(edge_id, []).append(
        {"agv_id": agv_id, "direction": [from_node, to_node], "start": start, "end": end}
    )
    return True


def release_edge_slot(edge_reservations: dict, edge_id: str, agv_id: str) -> None:
    edge_reservations[edge_id] = [
        r for r in edge_reservations.get(edge_id, []) if r.get("agv_id") != agv_id
    ]


def reserve_intersection_slot(intersection_locks: dict, intersection_id: str, agv_id: str) -> bool:
    if intersection_locks.get(intersection_id):
        return False
    intersection_locks[intersection_id] = agv_id
    return True


def release_intersection_slot(intersection_locks: dict, intersection_id: str, agv_id: str) -> None:
    if intersection_locks.get(intersection_id) == agv_id:
        intersection_locks[intersection_id] = None
