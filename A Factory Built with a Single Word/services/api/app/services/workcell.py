"""Robot workcell layer: robot arms, conveyors, packing stations.

The robot arm is a *task participant*, not a decorative animation:

* state machine (IDLE → WAITING_AGV → AGV_DOCKED → PRE_PICK → PICKING →
  LIFTING → TRANSFERRING → PLACING → VERIFYING → COMPLETED → RELEASING)
* safety interlocks — the arm only moves when the AGV is docked (speed==0,
  position locked), the station is free, safety zone is clear and the arm
  itself is not in ERROR
* visible action phases reported as `phase` so the 3D view can drive joint
  keyframes synchronised with the state machine
* cargo transfer: cargo visually moves AGV → gripper → conveyor

Conveyor: IDLE / RUNNING / BLOCKED / ERROR, moves cargo at conveyorSpeed.
PackingStation: cargo arrives → PACKING (3~8s) → PACKED → outbound buffer.

IMPORTANT — serializability: workcell state lives as **plain dicts** inside the
runtime snapshot so it survives JSON persistence (SQLite JSON column).  All
state machines here are pure functions over dicts; no class instances are
stored in `runtime["workcells"]`.  `create_arm_state` / `create_conveyor_state`
/ `create_packing_state` are the only constructors, and every transition is a
free function taking (state, ...) -> (next_state, events).
"""

from __future__ import annotations

from typing import Any

# ---------------------------------------------------------------
# Robot Arm state machine (dict-based, JSON-serializable)
# ---------------------------------------------------------------

ARM_PHASES = [
    "HOME",
    "PRE_PICK",
    "PICK",
    "LIFT",
    "TRANSFER",
    "PLACE",
    "RETRACT",
    "HOME",
]

ARM_STATES = {
    "IDLE",
    "WAITING_AGV",
    "AGV_DOCKED",
    "PRE_PICK",
    "PICKING",
    "LIFTING",
    "TRANSFERRING",
    "PLACING",
    "VERIFYING",
    "COMPLETED",
    "RELEASING",
    "ERROR",
}

# 状态 → 动画阶段映射（3D 渲染器按 phase 播放 joint keyframes）
ARM_STATE_PHASE: dict[str, str] = {
    "IDLE": "HOME",
    "WAITING_AGV": "HOME",
    "AGV_DOCKED": "HOME",
    "PRE_PICK": "PRE_PICK",
    "PICKING": "PICK",
    "LIFTING": "LIFT",
    "TRANSFERRING": "TRANSFER",
    "PLACING": "PLACE",
    "VERIFYING": "PLACE",
    "COMPLETED": "PLACE",
    "RELEASING": "RETRACT",
    "ERROR": "HOME",
}


def create_arm_state(arm_id: str, station_id: str, cycle_time: float = 4.5) -> dict[str, Any]:
    """Create a fresh robot-arm state (plain dict — JSON-serializable)."""
    return {
        "id": arm_id,
        "station_id": station_id,
        "state": "IDLE",
        "phase": "HOME",
        "phase_progress": 0.0,
        "phase_duration": 1.0,
        "cycle_time": cycle_time,
        "current_agv": None,
        "current_task": None,
        "current_cargo": None,
        "error": None,
        # metrics
        "task_count": 0,
        "success_count": 0,
        "failure_count": 0,
        "busy_time": 0.0,
        "idle_time": 0.0,
        "total_cycle_time": 0.0,
        "last_unload_event": None,  # UNLOAD_COMPLETE / CARGO_PICKED 等，供事件日志
        # RobotAction 计数（LOAD_AGV / UNLOAD_AGV 分开统计）
        "load_count": 0,
        "unload_count": 0,
        "completed_actions": 0,
        "current_action_id": None,
        "current_action_type": None,
        "actions": [],  # 最近 action 记录（actionId/type/cargoId/status）
    }


def arm_can_start(
    arm: dict[str, Any],
    agv: dict[str, Any] | None,
    station_free: bool,
    safety_clear: bool,
    conveyor_ready: bool = True,
    arm_mode: str = "UNLOAD",
) -> bool:
    """All interlocks must hold before the arm starts any motion.

    UNLOAD（出库下料）：AGV 必须 loaded（cargo 非空）——机械臂从 AGV 取货。
    LOAD（入库上料）：AGV 必须空车（cargo 为空）——机械臂把 conveyor 上的
    货物装到 AGV（conveyor 有货是前提）。
    """
    if arm["state"] == "ERROR":
        return False
    if agv is None:
        return False
    if agv.get("speed", 0.0) > 0.01:
        return False
    if not agv.get("position_locked", False):
        return False
    if arm_mode == "LOAD":
        # 入库：AGV 空车 + conveyor 有货
        if agv.get("load_status") == "loaded" or agv.get("cargo"):
            return False
        if not conveyor_ready:
            return False
    else:
        # 出库：AGV 必须载货
        if agv.get("load_status") != "loaded" and not agv.get("cargo"):
            return False
        if not conveyor_ready:
            return False
    if not station_free:
        return False
    if not safety_clear:
        return False
    return True


def _set_phase(arm: dict[str, Any], state: str) -> None:
    arm["state"] = state
    arm["phase"] = ARM_STATE_PHASE.get(state, "HOME")
    arm["phase_progress"] = 0.0


def arm_advance(
    arm: dict[str, Any],
    dt: float,
    agv: dict[str, Any] | None,
    station_free: bool,
    safety_clear: bool,
    conveyor_ready: bool = True,
    arm_mode: str = "UNLOAD",
) -> list[str]:
    """Advance the arm state machine. Returns event strings (for the log).

    *arm_mode*: UNLOAD（AGV → conveyor）/ LOAD（conveyor → AGV）。
    """
    events: list[str] = []
    state = arm["state"]

    if state == "ERROR":
        arm["idle_time"] += dt
        return events

    # ---- IDLE / WAITING_AGV: 等待 AGV dock ----
    if state in {"IDLE", "WAITING_AGV"}:
        if arm_mode == "LOAD":
            dock_states = {"locked_for_load", "waiting_load", "loading"}
        else:
            dock_states = {"locked_for_unload", "waiting_unload", "unloading"}
        if agv is not None and agv.get("state") in dock_states:
            if arm_can_start(arm, agv, station_free, safety_clear, conveyor_ready, arm_mode):
                _set_phase(arm, "AGV_DOCKED")
                arm["current_agv"] = agv["id"]
                arm["current_task"] = agv.get("task_id")
                if arm_mode == "LOAD":
                    # 入库：货物在 conveyor 上（gripper 从 conveyor 取货装车）
                    arm["current_cargo"] = arm.get("current_cargo") or (agv.get("cargo") or {}).get("id")
                else:
                    arm["current_cargo"] = (agv.get("cargo") or {}).get("id")
                events.append(f"ARM {arm['id']} AGV_DOCKED agv={arm['current_agv']} mode={arm_mode}")
            else:
                _set_phase(arm, "WAITING_AGV")
        else:
            _set_phase(arm, "WAITING_AGV")
        arm["idle_time"] += dt
        return events

    # ---- active cycle ----
    if state == "AGV_DOCKED":
        arm["busy_time"] += dt
        _set_phase(arm, "PRE_PICK")
        events.append(f"ARM {arm['id']} PRE_PICK cargo={arm['current_cargo']}")
    elif state == "PRE_PICK":
        arm["busy_time"] += dt
        arm["phase_progress"] += dt / 0.6
        if arm["phase_progress"] >= 1.0:
            _set_phase(arm, "PICKING")
            arm["last_unload_event"] = "CARGO_PICKED"
            events.append(f"ARM {arm['id']} PICKED cargo={arm['current_cargo']}")
    elif state == "PICKING":
        arm["busy_time"] += dt
        arm["phase_progress"] += dt / 0.8
        if arm["phase_progress"] >= 1.0:
            _set_phase(arm, "LIFTING")
    elif state == "LIFTING":
        arm["busy_time"] += dt
        arm["phase_progress"] += dt / 0.7
        if arm["phase_progress"] >= 1.0:
            _set_phase(arm, "TRANSFERRING")
            arm["last_unload_event"] = "CARGO_ON_ROBOT"
            events.append(f"ARM {arm['id']} LIFTED cargo={arm['current_cargo']}")
    elif state == "TRANSFERRING":
        arm["busy_time"] += dt
        arm["phase_progress"] += dt / 0.9
        if arm["phase_progress"] >= 1.0:
            _set_phase(arm, "PLACING")
            arm["last_unload_event"] = "CARGO_PLACED"
            events.append(f"ARM {arm['id']} PLACED cargo={arm['current_cargo']}")
    elif state == "PLACING":
        arm["busy_time"] += dt
        arm["phase_progress"] += dt / 0.8
        if arm["phase_progress"] >= 1.0:
            _set_phase(arm, "VERIFYING")
    elif state == "VERIFYING":
        arm["busy_time"] += dt
        arm["phase_progress"] += dt / 0.6
        if arm["phase_progress"] >= 1.0:
            _set_phase(arm, "COMPLETED")
            arm["success_count"] += 1
            arm["task_count"] += 1
            arm["completed_actions"] += 1
            arm["last_unload_event"] = "UNLOAD_COMPLETE"
            # RobotAction 计数：LOAD_AGV / UNLOAD_AGV 分开
            action_type = arm.get("current_action_type", "UNLOAD_AGV")
            if action_type == "LOAD_AGV":
                arm["load_count"] += 1
            else:
                arm["unload_count"] += 1
            arm["actions"].append(
                {
                    "action_id": arm.get("current_action_id") or f"ACT-{arm['completed_actions']:04d}",
                    "type": action_type,
                    "cargo_id": arm["current_cargo"],
                    "status": "COMPLETED",
                    "phase": "VERIFYING",
                    "progress": 1.0,
                }
            )
            arm["actions"] = arm["actions"][-20:]
            events.append(f"ARM {arm['id']} UNLOAD_COMPLETE cargo={arm['current_cargo']} type={action_type}")
    elif state == "COMPLETED":
        arm["busy_time"] += dt
        _set_phase(arm, "RELEASING")
        events.append(f"ARM {arm['id']} RELEASING agv={arm['current_agv']}")
    elif state == "RELEASING":
        arm["busy_time"] += dt
        arm["phase_progress"] += dt / 0.5
        if arm["phase_progress"] >= 1.0:
            # 释放：清空绑定，回到 IDLE
            arm["total_cycle_time"] += arm["cycle_time"]
            released_cargo = arm["current_cargo"]
            arm["current_agv"] = None
            arm["current_task"] = None
            arm["current_cargo"] = None
            _set_phase(arm, "IDLE")
            arm["last_unload_event"] = "WORKCELL_RELEASED"
            events.append(f"ARM {arm['id']} IDLE")
            events.append(released_cargo or "")  # cargo id 回传用于 conveyor 转移
    return events


def arm_utilization(arm: dict[str, Any]) -> float:
    total = arm["busy_time"] + arm["idle_time"]
    return arm["busy_time"] / total if total > 0 else 0.0


def arm_success_rate(arm: dict[str, Any]) -> float:
    return arm["success_count"] / arm["task_count"] if arm["task_count"] > 0 else 1.0


def serialize_arm(arm: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": arm["id"],
        "station_id": arm["station_id"],
        "state": arm["state"],
        "phase": arm["phase"],
        "progress": round(arm["phase_progress"], 2),
        "current_agv": arm["current_agv"],
        "current_task": arm["current_task"],
        "current_cargo": arm["current_cargo"],
        "error": arm["error"],
        "task_count": arm["task_count"],
        "success_count": arm["success_count"],
        "failure_count": arm["failure_count"],
        "cycle_time": round(arm["total_cycle_time"] / max(arm["task_count"], 1), 2),
        "utilization": round(arm_utilization(arm), 3),
        "success_rate": round(arm_success_rate(arm), 3),
        # RobotAction 指标
        "load_count": arm["load_count"],
        "unload_count": arm["unload_count"],
        "completed_actions": arm["completed_actions"],
        "current_action_id": arm.get("current_action_id"),
        "current_action_type": arm.get("current_action_type"),
        "actions": arm.get("actions", []),
    }


# ---------------------------------------------------------------
# Conveyor (dict-based)
# ---------------------------------------------------------------

CONVEYOR_STATES = ["IDLE", "RUNNING", "BLOCKED", "ERROR"]


def create_conveyor_state(conveyor_id: str, speed: float = 1.8, length: float = 200.0) -> dict[str, Any]:
    return {
        "id": conveyor_id,
        "speed": speed,
        "length": length,
        "state": "IDLE",
        "cargo_on_belt": [],  # list of {id, position}
    }


def conveyor_add_cargo(conveyor: dict[str, Any], cargo_id: str, inbound: bool = False) -> None:
    conveyor["cargo_on_belt"].append({"id": cargo_id, "position": 0.0, "inbound": inbound})
    conveyor["state"] = "RUNNING"


def conveyor_advance(conveyor: dict[str, Any], dt: float) -> list[str]:
    """Move cargo along the belt. Returns cargo ids that reached the end.

    Inbound cargo (waiting for LOAD_AGV at the workcell) stays at the pickup
    point — it must never reach the belt end (that path ships outbound cargo).
    """
    arrived: list[str] = []
    if conveyor["state"] != "RUNNING":
        return arrived
    for cargo in conveyor["cargo_on_belt"]:
        if cargo.get("inbound"):
            cargo["position"] = 0.0  # 停在机械臂取货点，等待 LOAD_AGV
            continue
        cargo["position"] += conveyor["speed"] * dt
        if cargo["position"] >= conveyor["length"]:
            arrived.append(cargo["id"])
    conveyor["cargo_on_belt"] = [c for c in conveyor["cargo_on_belt"] if c["position"] < conveyor["length"]]
    if not conveyor["cargo_on_belt"]:
        conveyor["state"] = "IDLE"
    return arrived


def serialize_conveyor(conveyor: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": conveyor["id"],
        "state": conveyor["state"],
        "speed": conveyor["speed"],
        "cargo": [c["id"] for c in conveyor["cargo_on_belt"]],
    }


# ---------------------------------------------------------------
# Packing Station (dict-based)
# ---------------------------------------------------------------

PACKING_STATES = ["IDLE", "PACKING", "PACKED", "BLOCKED", "ERROR"]


def create_packing_state(station_id: str, buffer_capacity: int = 4) -> dict[str, Any]:
    return {
        "id": station_id,
        "state": "IDLE",
        "buffer_capacity": buffer_capacity,
        "queue": [],
        "current_cargo": None,
        "pack_remaining": 0.0,
        "packed_count": 0,
    }


def _deterministic_hash(text: str) -> int:
    """确定性哈希（PYTHONHASHSEED 无关）——packing 时长必须可复现。"""
    return sum((index + 1) * ord(char) for index, char in enumerate(text))


def packing_enqueue(packing: dict[str, Any], cargo_id: str) -> bool:
    if len(packing["queue"]) >= packing["buffer_capacity"] and packing["current_cargo"]:
        return False
    packing["queue"].append(cargo_id)
    if packing["state"] == "IDLE" and packing["current_cargo"] is None:
        packing["current_cargo"] = packing["queue"].pop(0)
        packing["state"] = "PACKING"
        packing["pack_remaining"] = 3.0 + (_deterministic_hash(cargo_id) % 50) / 10.0  # 3.0 ~ 7.9s
    return True


def packing_advance(packing: dict[str, Any], dt: float) -> list[str]:
    events: list[str] = []
    if packing["state"] == "PACKING":
        packing["pack_remaining"] -= dt
        if packing["pack_remaining"] <= 0:
            packing["state"] = "PACKED"
            packing["packed_count"] += 1
            events.append(f"PACK {packing['id']} COMPLETED cargo={packing['current_cargo']}")
    elif packing["state"] == "PACKED":
        events.append(f"PACK {packing['id']} RELEASED cargo={packing['current_cargo']}")
        packing["current_cargo"] = None
        if packing["queue"]:
            packing["current_cargo"] = packing["queue"].pop(0)
            packing["state"] = "PACKING"
            packing["pack_remaining"] = 3.0 + (_deterministic_hash(packing["current_cargo"]) % 50) / 10.0
        else:
            packing["state"] = "IDLE"
    return events


def serialize_packing(packing: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": packing["id"],
        "state": packing["state"],
        "queue": packing["queue"],
        "current_cargo": packing["current_cargo"],
        "packed_count": packing["packed_count"],
    }


# ---------------------------------------------------------------
# Robot Workcell（站台级：wait/dock/exit + queue + arm 绑定）
# ---------------------------------------------------------------

WORKCELL_STATES = ["IDLE", "RESERVED", "WAITING_AGV", "DOCKING", "UNLOADING", "RELEASING", "BLOCKED", "ERROR"]


def create_workcell_state(
    workcell_id: str,
    robot_arm_id: str,
    wait_node_id: str,
    dock_node_id: str,
    exit_node_id: str,
    conveyor_id: str = "",
) -> dict[str, Any]:
    """Robot Workcell：AGV 主通道分叉出的独立下料单元。"""
    return {
        "id": workcell_id,
        "robot_arm_id": robot_arm_id,
        "wait_node_id": wait_node_id,
        "dock_node_id": dock_node_id,
        "exit_node_id": exit_node_id,
        "conveyor_id": conveyor_id,
        "status": "IDLE",
        "queue": [],          # 排队 AGV id
        "current_agv_id": None,
        "current_task_id": None,
        "dock_reserved_by": None,
        "dock_state": "FREE",  # FREE / RESERVED / OCCUPIED
        "task_count": 0,
        "busy_time": 0.0,
        "idle_time": 0.0,
        "avg_cycle_time": 0.0,
        "total_dock_wait": 0.0,
    }


def workcell_utilization(workcell: dict[str, Any]) -> float:
    total = workcell["busy_time"] + workcell["idle_time"]
    return workcell["busy_time"] / total if total > 0 else 0.0


def serialize_workcell(workcell: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": workcell["id"],
        "robot_arm_id": workcell["robot_arm_id"],
        "wait_node_id": workcell["wait_node_id"],
        "dock_node_id": workcell["dock_node_id"],
        "exit_node_id": workcell["exit_node_id"],
        "conveyor_id": workcell["conveyor_id"],
        "status": workcell["status"],
        "queue": workcell["queue"],
        "queue_length": len(workcell["queue"]),
        "current_agv_id": workcell["current_agv_id"],
        "current_task_id": workcell["current_task_id"],
        "dock_state": workcell["dock_state"],
        "dock_reserved_by": workcell["dock_reserved_by"],
        "task_count": workcell["task_count"],
        "utilization": round(workcell_utilization(workcell), 3),
        "avg_cycle_time": round(workcell["avg_cycle_time"], 2),
        "total_dock_wait": round(workcell["total_dock_wait"], 2),
    }


# 兼容旧引用（保持模块级 API 稳定）
RobotArmController = None  # type: ignore[assignment]  # 已被 dict 状态机取代
ConveyorController = None  # type: ignore[assignment]
PackingStationController = None  # type: ignore[assignment]
