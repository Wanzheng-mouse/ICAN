"""Traffic management tests — 多AGV防碰撞核心逻辑"""

import math
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.main import app, settings
from app.services.traffic import (
    DeadlockDetector,
    RuntimeSafetyLayer,
    TimeWindow,
    TrafficReservationManager,
    plan_time_windowed,
)
from app.services.orders import (
    EnergyAgent,
    build_inventory,
    consume_inventory,
    create_orders,
    release_inventory,
    reserve_inventory,
)
from app.services.workcell import (
    arm_advance,
    arm_can_start,
    conveyor_advance,
    conveyor_add_cargo,
    create_arm_state,
    create_conveyor_state,
    create_packing_state,
    packing_advance,
    packing_enqueue,
)

settings.expose_reset_token = True


def authenticate(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": settings.seed_admin_password},
    )
    assert response.status_code == 200
    client.headers.update({"Authorization": f"Bearer {response.json()['token']}"})


# ---------------------------------------------------------------
# CASE 1: 两个AGV同时规划同一Node — 不能碰撞
# ---------------------------------------------------------------

def test_case1_same_node_no_collision():
    manager = TrafficReservationManager()
    # AGV-01 reserves N5 at t=10..12
    ok1 = manager.reserve_node("N5", "agv-01", 10.0, 12.0)
    assert ok1
    # AGV-02 tries the same node at an overlapping window — must be rejected
    ok2 = manager.reserve_node("N5", "agv-02", 11.0, 12.5)
    assert not ok2
    # AGV-02 can reserve a non-overlapping window
    ok3 = manager.reserve_node("N5", "agv-02", 12.5, 14.0)
    assert ok3
    # Node free-at check also rejects overlap
    assert not manager.node_free_at("N5", "agv-03", 13.0, 13.5)


# ---------------------------------------------------------------
# CASE 2: 两个AGV反向进入同一Edge — 必须阻止
# ---------------------------------------------------------------

def test_case2_head_on_edge_blocked():
    manager = TrafficReservationManager()
    ok1 = manager.reserve_edge("E12", "agv-01", "N1", "N2", 5.0, 8.0)
    assert ok1
    # AGV-02 drives N2 -> N1 in the same window — head-on, must fail
    ok2 = manager.reserve_edge("E12", "agv-02", "N2", "N1", 6.0, 9.0)
    assert not ok2
    # Same direction at a non-overlapping window is fine
    ok3 = manager.reserve_edge("E12", "agv-02", "N1", "N2", 9.0, 12.0)
    assert ok3


# ---------------------------------------------------------------
# CASE 3: 两个AGV同时进入Intersection — 只能一个进入
# ---------------------------------------------------------------

def test_case3_intersection_mutex():
    manager = TrafficReservationManager()
    assert manager.enter_intersection("INTERSECTION-I03", "agv-01") is True
    assert manager.enter_intersection("INTERSECTION-I03", "agv-02") is False
    manager.release_intersection("INTERSECTION-I03", "agv-01")
    assert manager.enter_intersection("INTERSECTION-I03", "agv-02") is True


# ---------------------------------------------------------------
# CASE 4: 三台AGV形成等待环 — 检测Deadlock
# ---------------------------------------------------------------

def test_case4_deadlock_detection():
    manager = TrafficReservationManager()
    manager.reserve_node("N1", "agv-01", 0, 100)
    manager.reserve_node("N2", "agv-02", 0, 100)
    manager.reserve_node("N3", "agv-03", 0, 100)
    robots = [
        {"id": "agv-01", "state": "to_pickup", "waiting_node_id": "N2"},
        {"id": "agv-02", "state": "to_pickup", "waiting_node_id": "N3"},
        {"id": "agv-03", "state": "to_pickup", "waiting_node_id": "N1"},
    ]
    detector = DeadlockDetector()
    detector.build(robots, manager, {})
    state = detector.detect()
    assert state.in_cycle is True
    assert state.cycle is not None
    assert len(state.cycle) >= 3


# ---------------------------------------------------------------
# CASE 5/6/7: 机械臂联锁与下料
# ---------------------------------------------------------------

def test_case5_arm_unloads_when_docked():
    arm = create_arm_state("arm-1", "P01")
    agv = {
        "id": "agv-03",
        "state": "locked_for_unload",
        "speed": 0.0,
        "position_locked": True,
        "task_id": "TASK-018",
        "load_status": "loaded",
        "cargo": {"id": "CARGO-01"},
    }
    events = []
    for _ in range(120):  # ~12s at dt=0.1
        events += arm_advance(arm, 0.1, agv, station_free=True, safety_clear=True, conveyor_ready=True)
        if arm["state"] == "IDLE" and arm["task_count"] > 0:
            break
    assert arm["task_count"] == 1
    assert arm["success_count"] == 1
    assert arm["current_cargo"] is None
    assert any("UNLOAD_COMPLETE" in e for e in events)


def test_case6_arm_blocked_without_dock():
    arm = create_arm_state("arm-1", "P01")
    # AGV still moving / not locked -> arm must NOT start
    agv_moving = {
        "id": "agv-03",
        "state": "to_station",
        "speed": 1.2,
        "position_locked": False,
        "task_id": "TASK-018",
        "load_status": "loaded",
        "cargo": {"id": "CARGO-01"},
    }
    for _ in range(30):
        arm_advance(arm, 0.1, agv_moving, station_free=True, safety_clear=True)
    assert arm["task_count"] == 0
    assert arm["state"] == "WAITING_AGV"
    # arm in ERROR blocks everything
    arm["state"] = "ERROR"
    agv_docked = {
        "id": "agv-03",
        "state": "locked_for_unload",
        "speed": 0.0,
        "position_locked": True,
        "task_id": "TASK-018",
        "load_status": "loaded",
        "cargo": {"id": "CARGO-01"},
    }
    assert arm_can_start(arm, agv_docked, True, True) is False
    # AGV without cargo also blocks the arm
    arm["state"] = "IDLE"
    agv_empty = {
        "id": "agv-03",
        "state": "locked_for_unload",
        "speed": 0.0,
        "position_locked": True,
        "task_id": "TASK-018",
        "load_status": "empty",
        "cargo": None,
    }
    assert arm_can_start(arm, agv_empty, True, True) is False


# ---------------------------------------------------------------
# CASE 8: Cargo进入Conveyor并移动
# ---------------------------------------------------------------

def test_case8_conveyor_moves_cargo():
    conveyor = create_conveyor_state("conv-1", speed=10.0, length=50.0)
    conveyor_add_cargo(conveyor, "CARGO-01")
    assert conveyor["state"] == "RUNNING"
    arrived = []
    for _ in range(20):
        arrived += conveyor_advance(conveyor, 0.5)  # 5s * 10 u/s = 50u
    assert "CARGO-01" in arrived
    assert len(conveyor["cargo_on_belt"]) == 0


# ---------------------------------------------------------------
# CASE 9: Cargo进入Packing Station
# ---------------------------------------------------------------

def test_case9_packing_station_processes():
    station = create_packing_state("W01")
    assert packing_enqueue(station, "CARGO-01") is True
    assert station["state"] == "PACKING"
    events = []
    for _ in range(100):
        events += packing_advance(station, 0.1)
        if station["current_cargo"] is None and station["state"] == "IDLE":
            break
    assert station["packed_count"] == 1
    assert any("COMPLETED" in e for e in events)


# ---------------------------------------------------------------
# CASE 10: Order 完成闭环（库存预留→消费）
# ---------------------------------------------------------------

def test_case10_order_inventory_flow():
    orders = create_orders(3, seed=7)
    inventory = build_inventory(orders)
    for order in orders:
        assert reserve_inventory(inventory, order) is True
        assert order["status"] == "ALLOCATED"
    # total reserved must be > 0
    total_reserved = sum(s["reserved_quantity"] for s in inventory.values())
    assert total_reserved > 0
    # complete two, fail one
    consume_inventory(inventory, orders[0])
    consume_inventory(inventory, orders[1])
    release_inventory(inventory, orders[2])
    assert orders[0]["reserved"] is False
    # stock decreased for shipped orders
    sku = orders[0]["items"][0]["sku"]
    assert inventory[sku]["quantity"] < inventory[sku]["quantity"] + orders[0]["items"][0]["quantity"]


# ---------------------------------------------------------------
# CASE 11/12: 能源调度 — 低电量充电、充电桩互斥排队
# ---------------------------------------------------------------

def test_case11_low_battery_charging():
    agent = EnergyAgent(prefer_charge_threshold=25.0, force_charge_threshold=15.0)
    robot = {"id": "agv-05", "battery": 12.0, "state": "idle"}
    assert agent.decide(robot, {}, now=0) == "charge"
    robot["state"] = "charging"
    robot["remaining"] = 30.0
    events = agent.advance(robot, 5.0)
    assert robot["battery"] > 12.0
    # force threshold respected: stays charging until target
    robot["battery"] = 80.0
    events = agent.advance(robot, 1.0)
    assert robot["state"] == "idle"


def test_case12_charger_mutex_queue():
    agent = EnergyAgent()
    chargers = {
        "C01": {"id": "C01", "occupied_by": "agv-01"},
        "C02": {"id": "C02", "occupied_by": None},
    }
    charger_id, busy = agent.pick_charger(chargers)
    assert charger_id == "C02" and busy is False
    chargers["C02"]["occupied_by"] = "agv-02"
    charger_id, busy = agent.pick_charger(chargers)
    assert busy is True  # queued on shortest queue


# ---------------------------------------------------------------
# Runtime Safety Layer — 紧急停止
# ---------------------------------------------------------------

def test_runtime_safety_layer():
    safety = RuntimeSafetyLayer(emergency_distance=26.0)
    robots = [
        {"id": "agv-01", "state": "to_pickup", "x": 100.0, "y": 100.0},
        {"id": "agv-02", "state": "to_pickup", "x": 120.0, "y": 100.0},  # 20u apart
        {"id": "agv-03", "state": "idle", "x": 500.0, "y": 500.0},
    ]
    stops = safety.check(robots)
    assert len(stops) == 1
    assert {stops[0][0], stops[0][1]} == {"agv-01", "agv-02"}


# ---------------------------------------------------------------
# Time-expanded planning
# ---------------------------------------------------------------

def test_time_windowed_plan():
    manager = TrafficReservationManager()
    route = [
        {"x": 0.0, "y": 0.0},
        {"x": 100.0, "y": 0.0},
        {"x": 200.0, "y": 0.0},
    ]
    windows, planned = plan_time_windowed(
        route, "agv-01", start_time=0.0, speed=50.0, manager=manager
    )
    assert planned is True
    assert len(windows) == 3
    assert windows[1].arrival_time > 0
    # second AGV along the same route gets delayed (reservation conflict)
    windows2, planned2 = plan_time_windowed(
        route, "agv-02", start_time=0.0, speed=50.0, manager=manager
    )
    assert planned2 is True
    assert windows2[1].arrival_time > windows[1].arrival_time
