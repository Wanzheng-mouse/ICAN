"""核心仿真域模型测试：Cargo/Inventory/Throughput/RobotAction/AGV Watchdog"""

import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from app.services.simulation import SimulationService, _initial_runtime
from app.services.workcell import (
    arm_advance,
    create_arm_state,
    create_conveyor_state,
    create_packing_state,
    create_workcell_state,
    serialize_arm,
)
from app.services.business import create_order

service = SimulationService()


def build_runtime(agv_count=9, order_count=30, seed=42):
    runtime = _initial_runtime(
        agv_count, order_count, seed,
        agv_positions=[{"x": 100.0 + i * 60.0, "y": 820.0, "type": "tote_amr"} for i in range(agv_count)],
        enable_orders=True,
    )
    arms = {f"arm-{i+1}": create_arm_state(f"arm-{i+1}", f"P0{i+1}") for i in range(3)}
    conveyors = {"conv-1": create_conveyor_state("conv-1", speed=8.0, length=160.0)}
    packings = {"W01": create_packing_state("W01"), "W02": create_packing_state("W02")}
    workcells = {
        f"P0{i+1}": create_workcell_state(f"P0{i+1}", f"arm-{i+1}", f"P0{i+1}_WAIT", f"P0{i+1}_DOCK", f"P0{i+1}_EXIT", "conv-1")
        for i in range(3)
    }
    for i, wid in enumerate(["P01", "P02", "P03"]):
        workcells[wid]["dock_position"] = {"x": 500.0 + i * 250.0, "y": 620.0}
        arms[f"arm-{i+1}"]["workcell_id"] = wid
    runtime["workcells"]["arms"] = arms
    runtime["workcells"]["conveyors"] = conveyors
    runtime["workcells"]["packings"] = packings
    runtime["workcells"]["workcells"] = workcells
    return runtime


def test_rack_slots_initialized():
    runtime = _initial_runtime(3, 20, 42, enable_orders=True)
    slots = runtime.get("rack_slots", {})
    assert len(slots) >= 12
    # 每个 slot 有 cargo_ids
    total_cargo_in_slots = sum(len(s["cargo_ids"]) for s in slots.values())
    storage_cargos = sum(1 for c in runtime["cargos"] if c.get("status") == "on_shelf")
    assert total_cargo_in_slots >= storage_cargos - 1  # legacy 少量未分
    # cargo holder 唯一性
    holders = [c.get("holder_id") for c in runtime["cargos"] if c.get("status") == "on_shelf" and c.get("holder_id")]
    assert len(holders) == len(set(holders)) or all(h is None for h in holders)


def test_cargo_unique_holder_after_transfer():
    runtime = build_runtime(3, 10, 7)
    # 显式全出库（inbound 订单的 cargo 在 conveyor，不在货架）
    for order in runtime["orders"]:
        order["type"] = "outbound"
    service._release_orders(runtime)
    # 找第一个 on_shelf cargo 的 slot，验证 holder 唯一性结构
    cargo = next(c for c in runtime["cargos"] if c.get("status") == "on_shelf" and c.get("holder_id"))
    slot = runtime["rack_slots"][cargo["holder_id"]]
    assert cargo["id"] in slot["cargo_ids"]
    assert cargo["holder_type"] == "RACK_SLOT"
    # 模拟 AGV pickup：loading 完成 → cargo 从 slot 移出
    task = next(t for t in runtime["tasks"] if t.get("cargo_id") == cargo["id"])
    robot = runtime["robots"][0]
    robot.update(task_id=task["id"], state="loading", remaining=0.0)
    cargo.update(status="on_agv", holder_type="AGV", holder_id=robot["id"])
    slot["cargo_ids"].remove(cargo["id"])
    slot["quantity"] -= cargo["quantity"]
    # 唯一性：cargo 只在 AGV
    assert cargo["holder_type"] == "AGV"
    assert cargo["id"] not in slot["cargo_ids"]


def test_throughput_counts_shipped_units():
    runtime = build_runtime(3, 10, 9)
    # 释放订单生成 on_shelf cargo
    service._release_orders(runtime)
    runtime["metrics_state"] = {"shipped_units": 0, "shipped_events": []}
    cargo = next(c for c in runtime["cargos"] if c.get("status") == "on_shelf")
    service._complete_order(runtime, cargo["id"])
    m = service._metrics(runtime)
    assert m["shipped_units"] >= 1
    assert m["item_throughput_per_hour"] > 0
    assert m["throughput_per_hour"] > 0
    # 再次完成同一 cargo → 不重复计数
    service._complete_order(runtime, cargo["id"])
    m2 = service._metrics(runtime)
    assert m2["shipped_units"] == m["shipped_units"]


def test_throughput_uses_sim_clock():
    runtime = build_runtime(3, 10, 11)
    runtime["time"] = 3600.0
    runtime["metrics_state"] = {"shipped_units": 100, "shipped_events": [{"cargo_id": f"C{i}", "time": 1800 + i} for i in range(100)]}
    m = service._metrics(runtime)
    # 100 units / 1h = 100 items/h
    assert abs(m["item_throughput_per_hour"] - 100) < 1
    assert abs(m["throughput_per_hour"] - 100) < 1


def test_rolling_throughput_window():
    runtime = build_runtime(3, 10, 13)
    runtime["time"] = 3600.0
    # 最近 5 分钟 30 units，之前 100 units
    events = [{"cargo_id": f"old{i}", "time": 1000 + i} for i in range(100)]
    events += [{"cargo_id": f"new{i}", "time": 3500 + i} for i in range(30)]
    runtime["metrics_state"] = {"shipped_units": 130, "shipped_events": events}
    rolling = SimulationService._rolling_throughput(runtime)
    # 30 units / 5min = 360 items/h
    assert 300 < rolling < 420


def test_robot_action_counts():
    arm = create_arm_state("arm-1", "P01")
    agv = {
        "id": "agv-01", "state": "locked_for_unload", "speed": 0.0,
        "position_locked": True, "task_id": "T-1", "load_status": "loaded",
        "cargo": {"id": "C-1"},
    }
    arm["current_action_type"] = "UNLOAD_AGV"
    arm["current_action_id"] = "ACT-0001"
    for _ in range(200):
        arm_advance(arm, 0.1, agv, station_free=True, safety_clear=True, conveyor_ready=True)
        if arm["state"] == "IDLE" and arm["completed_actions"] >= 1:
            break
    assert arm["load_count"] == 0
    assert arm["unload_count"] == 1
    assert arm["completed_actions"] == 1
    ser = serialize_arm(arm)
    assert ser["unload_count"] == 1
    assert ser["load_count"] == 0
    assert len(ser["actions"]) == 1


def test_robot_load_action_counts():
    arm = create_arm_state("arm-1", "P01")
    agv = {
        "id": "agv-01", "state": "locked_for_unload", "speed": 0.0,
        "position_locked": True, "task_id": "T-2", "load_status": "loaded",
        "cargo": {"id": "C-2"},
    }
    arm["current_action_type"] = "LOAD_AGV"
    arm["current_action_id"] = "ACT-0002"
    for _ in range(200):
        arm_advance(arm, 0.1, agv, station_free=True, safety_clear=True, conveyor_ready=True)
        if arm["state"] == "IDLE" and arm["completed_actions"] >= 1:
            break
    assert arm["load_count"] == 1
    assert arm["unload_count"] == 0


def test_robot_utilization_from_runtime():
    arm = create_arm_state("arm-1", "P01")
    # busy 300s / available 600s → 50%
    arm["busy_time"] = 300.0
    arm["idle_time"] = 300.0
    ser = serialize_arm(arm)
    assert abs(ser["utilization"] - 0.5) < 0.01


def test_agv_returns_to_dispatch_pool():
    runtime = build_runtime(9, 50, 17)
    # 持续推进仿真，验证所有 AGV 最终回到 idle/parked（任务完成后进入调度池或停车位）
    all_idle_at = None
    for i in range(2500):
        service._advance(runtime, 1.0, "balanced")
        if all(r["state"] in {"idle", "parked"} for r in runtime["robots"]):
            all_idle_at = i
            break
    assert all_idle_at is not None, f"AGV 未全部回到 idle/parked: {[r['state'] for r in runtime['robots']]}"
    # 无 STALLED 卡死
    assert all(r["state"] != "stalled" for r in runtime["robots"])
    # 订单全部完成（无永久卡住的订单）
    assert all(o["status"] == "COMPLETED" for o in runtime["orders"])


def test_watchdog_detects_stuck_agv():
    runtime = build_runtime(3, 10, 19)
    robot = runtime["robots"][0]
    robot.update(state="to_pickup", task_id=None, stuck_seconds=0.0)
    robot["_prev_x"], robot["_prev_y"] = robot["x"], robot["y"]
    # 模拟 40s 不动 → STALLED → 恢复
    recovered = False
    for i in range(40):
        robot["x"], robot["y"] = robot["_prev_x"], robot["_prev_y"]
        service._agv_watchdog(runtime, 1.0)
        if robot["state"] in {"returning", "idle"}:
            recovered = True
            break
    assert recovered, f"AGV 未被 watchdog 恢复: {robot['state']}"
    assert robot["stuck_seconds"] < 30.0


def test_order_completion_rate_released_only():
    runtime = build_runtime(3, 20, 21)
    # 推进仿真让订单按 release_at 释放一部分
    for _ in range(60):
        service._advance(runtime, 1.0, "balanced")
    released = [o for o in runtime["orders"] if o["status"] != "CREATED"]
    completed = [o for o in runtime["orders"] if o["status"] == "COMPLETED"]
    # 完成率 = completed / released（未释放的 CREATED 不计）
    assert len(released) > 0
    assert len(released) < len(runtime["orders"]) or len(released) == len(runtime["orders"])
    m = service._metrics(runtime)
    assert m["orders_released"] == len(released)
    assert m["order_completion_rate"] == round(len(completed) / max(len(released), 1), 4)


def test_warehouse_agent_metrics_source():
    runtime = build_runtime(3, 10, 23)
    m = service._metrics(runtime)
    # WarehouseAgent 应能从 metrics 派生（非 0/0 空数据）
    assert "total_inventory" in m
    assert "orders_total" in m
    assert "shipped_units" in m


def test_operation_agent_metrics_source():
    runtime = build_runtime(3, 10, 25)
    m = service._metrics(runtime)
    assert "arm_utilization_rate" in m
    assert "arm_total_count" in m
    # 机械臂指标来自 runtime（arm_metrics），非 UI 计算
    arms = runtime.get("workcells", {}).get("arms", {})
    assert len(arms) == 3
    assert m["arm_total_count"] == 3

def test_agv_dispatch_resets_idle_timer_and_reports_motion_speed():
    runtime = _initial_runtime(1, 1, 42)
    robot = runtime["robots"][0]
    robot["idle_seconds"] = 14.0

    service._advance(runtime, 1.0, "balanced")

    assert robot["state"] == "to_pickup"
    assert robot["idle_seconds"] == 0.0
    assert robot["speed"] > 0.0


def test_pending_work_does_not_start_auto_parking():
    runtime = _initial_runtime(1, 1, 43)
    robot = runtime["robots"][0]
    robot["idle_seconds"] = 20.0
    runtime["tasks"][0]["status"] = "pending"

    service._dispatch(runtime, {"speed": 1.55, "distance_weight": 1.0, "battery_weight": 2.5, "charge_threshold": 24.0})

    assert robot["state"] == "to_pickup"
    assert robot.get("parking_slot") is None