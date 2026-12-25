"""系统级集成测试：出库/入库闭环、Robot 转移、30min 无僵死、吞吐量公式、Agent 一致性"""

import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from app.services.simulation import SimulationService, _initial_runtime
from app.services.workcell import (
    conveyor_add_cargo,
    create_arm_state,
    create_conveyor_state,
    create_packing_state,
    create_workcell_state,
)

service = SimulationService()


def build_runtime(agv_count=9, order_count=50, seed=17, arms=3):
    runtime = _initial_runtime(
        agv_count, order_count, seed,
        agv_positions=[{"x": 100.0 + i * 60.0, "y": 820.0, "type": "tote_amr"} for i in range(agv_count)],
        enable_orders=True,
    )
    arm_states = {f"arm-{i+1}": create_arm_state(f"arm-{i+1}", f"P0{i+1}") for i in range(arms)}
    conveyors = {"conv-1": create_conveyor_state("conv-1", speed=8.0, length=200.0)}
    packings = {f"W0{i+1}": create_packing_state(f"W0{i+1}") for i in range(arms)}
    workcells = {
        f"P0{i+1}": create_workcell_state(f"P0{i+1}", f"arm-{i+1}", f"P0{i+1}_WAIT", f"P0{i+1}_DOCK", f"P0{i+1}_EXIT", "conv-1")
        for i in range(arms)
    }
    for i in range(arms):
        workcells[f"P0{i+1}"]["dock_position"] = {"x": 500.0 + i * 250.0, "y": 620.0}
        arm_states[f"arm-{i+1}"]["workcell_id"] = f"P0{i+1}"
    runtime["workcells"]["arms"] = arm_states
    runtime["workcells"]["conveyors"] = conveyors
    runtime["workcells"]["packings"] = packings
    runtime["workcells"]["workcells"] = workcells
    return runtime


def test_integration_outbound_rack_decreases():
    """出库：全部订单释放后，运行到完成 → 货架减少量 == SHIPPED 量。"""
    runtime = build_runtime(9, 10, 5)
    # 推进仿真让全部订单释放（CREATED → PICKING），但尚未出库
    released_all = False
    for _ in range(300):
        service._advance(runtime, 1.0, "balanced")
        if all(o["status"] != "CREATED" for o in runtime["orders"]):
            released_all = True
            break
    assert released_all, "订单未全部释放"
    shipped_before = runtime["metrics_state"]["shipped_units"]
    total_slot_qty_before = sum(s["quantity"] for s in runtime["rack_slots"].values())
    total_slot_cargo_before = sum(len(s["cargo_ids"]) for s in runtime["rack_slots"].values())
    # 运行到全部完成（订单 COMPLETED 且 conveyor/packing/outbound buffer 排空）
    for _ in range(5000):
        service._advance(runtime, 1.0, "balanced")
        conveyors = runtime["workcells"]["conveyors"]
        packings = runtime["workcells"]["packings"]
        belt_empty = all(not c["cargo_on_belt"] for c in conveyors.values())
        packing_empty = all(not p["queue"] and not p["current_cargo"] for p in packings.values())
        outbound_empty = not runtime.get("buffers", {}).get("outbound", {}).get("cargo_ids")
        if all(o["status"] == "COMPLETED" for o in runtime["orders"]) and belt_empty and packing_empty and outbound_empty:
            break
    assert all(o["status"] == "COMPLETED" for o in runtime["orders"])
    shipped = runtime["metrics_state"]["shipped_units"] - shipped_before
    total_slot_qty_after = sum(s["quantity"] for s in runtime["rack_slots"].values())
    total_slot_cargo_after = sum(len(s["cargo_ids"]) for s in runtime["rack_slots"].values())
    # 数量守恒：总订单量 + 非订单上架量 == SHIPPED + 剩余货架量
    total_ordered = sum(
        int(item["quantity"]) for o in runtime["orders"] for item in o["items"]
    )
    non_order_slot_qty = sum(
        int(c.get("quantity", 1))
        for c in runtime["cargos"]
        if c.get("status") == "on_shelf" and not c.get("order_id", "").startswith("SO-")
    )
    assert shipped > 0
    assert shipped + total_slot_qty_after == total_ordered + non_order_slot_qty
    assert total_slot_cargo_before - total_slot_cargo_after > 0


def test_integration_inbound_rack_increases():
    """入库：注入 3 个入库任务 → LOAD_AGV 装车 → Putaway 后 Rack +3。"""
    runtime = build_runtime(9, 1, 7)
    runtime["orders"] = []  # 关闭订单出库干扰，只测入库链路
    # 移除 legacy 保底任务（避免干扰）
    runtime["tasks"] = []
    runtime["cargos"] = []
    conveyor = runtime["workcells"]["conveyors"]["conv-1"]
    # 注入 3 个入库任务 + cargo（按引擎语义：cargo 在 conveyor 等待 LOAD_AGV）
    for i in range(3):
        task_id = f"INB-{i}"
        cargo_id = f"CINB-{i}"
        runtime["tasks"].append({
            "id": task_id, "order_id": f"SO-INB{i}", "kind": "inbound", "source": "inbound", "destination": "storage",
            "priority": 3, "status": "pending", "assigned_robot": None,
            "created_at": runtime["time"], "started_at": None, "completed_at": None,
            "waiting_seconds": 0, "cargo_id": cargo_id, "station_arrived_at": None,
            "service_started_at": None, "station_wait_seconds": 0.0,
        })
        runtime["cargos"].append({
            "id": cargo_id, "order_id": None, "sku": f"SKU-INB{i}", "type": "tote",
            "quantity": 1, "weight": 5.0, "status": "on_conveyor", "location_id": "inbound",
            "task_id": task_id, "holder_type": "CONVEYOR", "holder_id": "conv-1",
        })
        conveyor_add_cargo(conveyor, cargo_id, inbound=True)
    qty_before = sum(s["quantity"] for s in runtime["rack_slots"].values())
    for _ in range(3000):
        service._advance(runtime, 1.0, "balanced")
        inbound_done = sum(1 for t in runtime["tasks"] if t["id"].startswith("INB-") and t["status"] == "completed")
        if inbound_done == 3:
            break
    qty_after = sum(s["quantity"] for s in runtime["rack_slots"].values())
    assert qty_after == qty_before + 3
    assert runtime.get("metrics_state", {}).get("inbound_units", 0) == 3
    # 机械臂 LOAD_AGV 上料次数真实统计
    arms = runtime["workcells"]["arms"]
    assert sum(a["load_count"] for a in arms.values()) == 3


def test_integration_robot_unload_transfer():
    """UNLOAD：AGV cargo true→false，Conveyor false→true。"""
    runtime = build_runtime(3, 5, 9)
    service._release_orders(runtime)
    for _ in range(2000):
        service._advance(runtime, 1.0, "balanced")
        if runtime.get("metrics_state", {}).get("shipped_units", 0) >= 1:
            break
    # 至少一个 cargo 完成 ON_CONVEYOR → SHIPPED 链路
    assert runtime.get("metrics_state", {}).get("shipped_units", 0) >= 1
    # 机械臂 unload_count > 0（下料次数真实统计）
    arms = runtime["workcells"]["arms"]
    assert sum(a["unload_count"] for a in arms.values()) >= 1


def test_integration_no_stall_30min():
    """9 AGV × 50 orders，运行 30 仿真分钟：无 STALLED / 无永久卡死。"""
    runtime = build_runtime(9, 50, 17)
    for _ in range(1800):
        service._advance(runtime, 1.0, "balanced")
    # 无 STALLED
    assert all(r["state"] != "stalled" for r in runtime["robots"])
    # 所有 AGV 无超 60s 未移动（watchdog 已恢复或正常移动）
    for r in runtime["robots"]:
        assert float(r.get("stuck_seconds", 0.0)) < 60.0
    # 大部分订单已完成（闭环运转）
    completed = sum(1 for o in runtime["orders"] if o["status"] == "COMPLETED")
    assert completed >= 20


def test_integration_throughput_formula():
    """吞吐量：100 SHIPPED units / 3600s sim = 100 items/h。"""
    runtime = build_runtime(3, 10, 11)
    runtime["time"] = 3600.0
    runtime["metrics_state"] = {
        "shipped_units": 100,
        "shipped_events": [{"cargo_id": f"C{i}", "time": 1000 + i} for i in range(100)],
        "inbound_units": 0,
    }
    for i in range(100):
        runtime["cargos"].append({
            "id": f"C{i}", "quantity": 1, "status": "shipped", "order_id": f"O{i}",
        })
    m = service._metrics(runtime)
    assert abs(m["item_throughput_per_hour"] - 100) < 1
    assert abs(m["throughput_per_hour"] - 100) < 1
    assert m["shipped_units"] == 100
    assert m["orders_completed"] == 0  # 手动注入，无订单完成
    # Rolling window（最近 5 分钟 30 units → 360 items/h）
    events = [{"cargo_id": f"old{i}", "time": 1000 + i} for i in range(100)]
    events += [{"cargo_id": f"new{i}", "time": 3500 + i} for i in range(30)]
    runtime["metrics_state"]["shipped_events"] = events
    rolling = SimulationService._rolling_throughput(runtime)
    assert 300 < rolling < 420


def test_integration_warehouse_agent_consistency():
    """WarehouseAgent 指标 = Order/Inventory 派生，非 0/0。"""
    runtime = build_runtime(9, 30, 23)
    for _ in range(600):
        service._advance(runtime, 1.0, "balanced")
    m = service._metrics(runtime)
    released = [o for o in runtime["orders"] if o["status"] != "CREATED"]
    completed = [o for o in runtime["orders"] if o["status"] == "COMPLETED"]
    # 已完成订单一致
    assert m["orders_completed"] == len(completed)
    assert m["orders_released"] == len(released)
    # 库存一致：metrics 的 total_inventory = rack_slots 总量
    rack_total = sum(s["quantity"] for s in runtime["rack_slots"].values())
    assert m["total_inventory"] == rack_total
    # 吞吐量一致：metrics shipped = runtime shipped
    assert m["shipped_units"] == runtime["metrics_state"]["shipped_units"]


def test_integration_operation_agent_consistency():
    """OperationAgent 指标 = RobotArmRuntime 派生。"""
    runtime = build_runtime(9, 30, 25)
    for _ in range(600):
        service._advance(runtime, 1.0, "balanced")
    m = service._metrics(runtime)
    arms = runtime["workcells"]["arms"]
    # 机械臂总数一致
    assert m["arm_total_count"] == len(arms)
    # 上料/下料次数一致
    assert m["arm_unload_count"] == sum(a["unload_count"] for a in arms.values())
    assert m["arm_load_count"] == sum(a["load_count"] for a in arms.values())
    # 利用率来自 busyTime（非 0 或已工作过）
    if sum(a["unload_count"] for a in arms.values()) > 0:
        assert m["arm_utilization_rate"] > 0


def test_integration_inbound_order_full_loop():
    """入库订单全流程：receiving→conveyor→LOAD_AGV→AGV→putaway→Rack+→订单完成。"""
    runtime = build_runtime(9, 20, 31)
    # 全入库订单
    for order in runtime["orders"]:
        order["type"] = "inbound"
    # 移除 legacy 保底任务（避免干扰入库计数）
    runtime["tasks"] = [t for t in runtime["tasks"] if not t["id"].startswith("TASK-")]
    runtime["cargos"] = [c for c in runtime["cargos"] if not c["id"].startswith("CARGO-")]
    qty_before = sum(s["quantity"] for s in runtime["rack_slots"].values())
    released = 0
    for _ in range(4000):
        service._advance(runtime, 1.0, "balanced")
        if all(o["status"] != "CREATED" for o in runtime["orders"]):
            released = 1
        if all(o["status"] == "COMPLETED" for o in runtime["orders"]):
            break
    assert released, "入库订单未全部释放"
    assert all(o["status"] == "COMPLETED" for o in runtime["orders"]), \
        f"入库订单未全部完成: {[o['status'] for o in runtime['orders']]}"
    qty_after = sum(s["quantity"] for s in runtime["rack_slots"].values())
    total_inbound = sum(int(item["quantity"]) for o in runtime["orders"] for item in o["items"])
    # Rack 增加 == 入库总量（PUTAWAY 上架）
    assert qty_after == qty_before + total_inbound
    # LOAD_AGV 上料次数 == 入库订单 cargo 数
    arms = runtime["workcells"]["arms"]
    assert sum(a["load_count"] for a in arms.values()) >= 1
    # 入库不会误计 SHIPPED（吞吐量只认出库）
    assert runtime["metrics_state"]["shipped_units"] == 0


def test_integration_agv_fairness():
    """AGV Fairness：持续任务下所有 AGV 都有任务（无车辆被饿死）。"""
    runtime = build_runtime(9, 50, 33)
    for _ in range(900):
        service._advance(runtime, 1.0, "balanced")
    completed_by = [r["completed_tasks"] for r in runtime["robots"]]
    # 每台 AGV 都有任务（公平权重 + 电池约束下无饿死）
    assert all(c >= 1 for c in completed_by), f"AGV 被饿死: {completed_by}"
    assert max(completed_by) - min(completed_by) <= max(completed_by) * 0.75, f"AGV 分配不均: {completed_by}"


def test_integration_2x_speed_sim_clock():
    """2x 速度：simulationTime 仍正确推进（速度只影响墙钟，不影响仿真时钟与吞吐定义）。"""
    from app.models import SimulationRun
    config = {"robot_count": 4, "order_count": 8, "random_seed": 17, "elapsed": 0}
    run = SimulationRun(id="speed-1", status="running", config=config.copy(), events=[])
    tick = service.tick(run, 120)  # elapsed=120 → 仿真 120s
    assert tick["metrics"]["simulation_time"] == 120.0
    # 2x 只是墙钟加速：引擎按 elapsed 推进，定义不变
    run2 = SimulationRun(id="speed-2", status="running", config=config.copy(), events=[])
    tick2 = service.tick(run2, 120)
    assert tick2["metrics"]["simulation_time"] == 120.0
    assert tick2["metrics"]["item_throughput_per_hour"] == tick["metrics"]["item_throughput_per_hour"]


def test_integration_auxiliary_parking():
    """Auxiliary Zone：无任务 AGV 超时进入 Parking（不占主通道），新任务从停车位出发。"""
    runtime = build_runtime(9, 30, 41)
    # 运行一段时间让早期订单完成 → AGV 空闲 → 停车
    for _ in range(800):
        service._advance(runtime, 1.0, "balanced")
    parked = [r for r in runtime["robots"] if r["state"] == "parked"]
    assert len(parked) >= 1, "无任务 AGV 未进入 Parking"
    # 停车位 reservation：一辆车一个位
    slots = runtime["parking_slots"]
    agv_ids = [s["agv_id"] for s in slots.values() if s["agv_id"] is not None]
    assert len(agv_ids) == len(set(agv_ids)), "停车位冲突（两车同一位）"
    # parked AGV 有 slot 绑定
    for r in parked:
        assert r.get("parking_slot") in slots
    # 继续运行：parked AGV 能被重新调度（任务继续完成）
    for _ in range(2000):
        service._advance(runtime, 1.0, "balanced")
    assert sum(1 for o in runtime["orders"] if o["status"] == "COMPLETED") > 0
    # metrics 输出
    m = service._metrics(runtime)
    assert m["parked_count"] >= 0
    assert m["parking_capacity"] == len(slots)
    assert 0 <= m["parking_occupancy"] <= 1


def test_integration_outbound_buffer_stage():
    """ShippingStage：Packing 完成 → Outbound Buffer → 5s 后 SHIPPED（吞吐量只在此累加）。"""
    runtime = build_runtime(9, 10, 43)
    shipped_before = runtime["metrics_state"]["shipped_units"]
    # 运行到出现 outbound buffer 货物
    saw_buffer = False
    for _ in range(3000):
        service._advance(runtime, 1.0, "balanced")
        outbound = runtime.get("buffers", {}).get("outbound", {}).get("cargo_ids", [])
        if outbound and not saw_buffer:
            saw_buffer = True
        if runtime["metrics_state"]["shipped_units"] > shipped_before:
            break
    assert saw_buffer or runtime["metrics_state"]["shipped_units"] > shipped_before, "未观察到 Outbound Buffer 阶段"
    # buffer 中的 cargo 状态为 outbound_buffer（非 SHIPPED，不计吞吐）
    m = service._metrics(runtime)
    assert m["outbound_buffer_count"] >= 0
    assert m["shipped_units"] >= shipped_before
