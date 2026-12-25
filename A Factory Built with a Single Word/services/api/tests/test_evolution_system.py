"""方案进化系统测试：意图解析/诊断/NSGA-II/Headless/Pareto/推荐/应用/回滚/多Seed"""

import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# pytest 的 conftest 把 DB 指向临时空库（TestClient lifespan 建表；直接 SessionLocal 需显式建表）
from app.database import engine
from app.models import Base

Base.metadata.create_all(engine)

from app.services.evolution_optim import (
    NSGA2Optimizer,
    Objective,
    Constraint,
    build_objectives,
    build_constraints,
    non_dominated_rank,
    parse_intent,
    run_diagnosis,
)
from app.services.ai_advisor import RuleBasedAdvisor, get_ai_advisor
from app.services.evolution_manager import EvolutionManager, headless_simulate
from app.database import SessionLocal
from app.models import (
    EvolutionCandidate,
    EvolutionExperiment,
    SimulationRun,
    StrategyVersion,
)
from app.services.simulation import simulation_service, _initial_runtime
from app.services.workcell import create_arm_state, create_conveyor_state, create_packing_state, create_workcell_state


def build_test_run(seed=42, order_count=10):
    """构造带完整 workcell 的 baseline run（场景订单模式）。"""
    runtime = _initial_runtime(
        6, order_count, seed,
        agv_positions=[{"x": 100.0 + i * 100.0, "y": 820.0, "type": "tote_amr"} for i in range(6)],
        enable_orders=True,
    )
    arms = {f"arm-{i+1}": create_arm_state(f"arm-{i+1}", f"P0{i+1}") for i in range(3)}
    conveyors = {"conv-1": create_conveyor_state("conv-1", speed=8.0, length=200.0)}
    packings = {f"W0{i+1}": create_packing_state(f"W0{i+1}") for i in range(3)}
    workcells = {
        f"P0{i+1}": create_workcell_state(f"P0{i+1}", f"arm-{i+1}", f"P0{i+1}_WAIT", f"P0{i+1}_DOCK", f"P0{i+1}_EXIT", "conv-1")
        for i in range(3)
    }
    for i in range(3):
        workcells[f"P0{i+1}"]["dock_position"] = {"x": 500.0 + i * 250.0, "y": 620.0}
        arms[f"arm-{i+1}"]["workcell_id"] = f"P0{i+1}"
    runtime["workcells"]["arms"] = arms
    runtime["workcells"]["conveyors"] = conveyors
    runtime["workcells"]["packings"] = packings
    runtime["workcells"]["workcells"] = workcells
    return SimulationRun(
        id=f"run-{seed}-{order_count}", project_id="proj-test", scenario_id="scene-test",
        status="completed", config={
            "runtime_snapshot": runtime, "initial_runtime_snapshot": runtime,
            "random_seed": seed, "order_count": order_count, "robot_count": 6,
        },
        metrics=simulation_service._metrics(runtime), events=[],
    )


def test_intent_parse_throughput_no_more_agv():
    """Test 4：自然语言解析目标与约束。"""
    intent = parse_intent("在不增加AGV数量的情况下，把吞吐量提升20%，同时降低拥堵")
    keys = [o["key"] for o in intent["objectives"]]
    assert "item_throughput" in keys
    assert "congestion" in keys
    assert any(o.get("target_improvement") == 0.2 for o in intent["objectives"])
    assert any(c["key"] == "agv_count_max" for c in intent["constraints"])


def test_intent_parse_basic():
    assert parse_intent("提高吞吐量")["objectives"][0]["key"] == "item_throughput"
    assert parse_intent("节能优化")["objectives"][0]["key"] in {"energy_per_order", "item_throughput"}
    fallback = parse_intent("随便优化一下")
    assert fallback["objectives"]


def test_diagnosis_rules():
    metrics = {"workcell_queue_length": 5.0, "average_wait_seconds": 20.0, "item_throughput_per_hour": 30.0}
    findings = run_diagnosis(metrics)
    types = {f["type"] for f in findings}
    assert "WORKCELL_BOTTLENECK" in types
    assert "AGV_HIGH_WAIT" in types
    assert "LOW_THROUGHPUT" in types
    assert all(f["recommended_variables"] for f in findings)


def test_nsga2_generates_population_and_pareto():
    objectives = [Objective("item_throughput", "max", 1.0), Objective("order_cycle_time", "min", 1.0)]
    constraints = [Constraint("collision_free", "eq", 0, True)]
    opt = NSGA2Optimizer(
        ["speed", "distance_weight", "battery_weight", "charge_threshold"],
        objectives, constraints, population_size=8, generations=3, seed=7,
    )
    pop = opt.generate_initial_population()
    assert len(pop) == 8
    for genome in pop:
        assert "speed" in genome and "distance_weight" in genome
    # 模拟评估：吞吐越高越好、周期越短越好
    for i, genome in enumerate(pop):
        metrics = {
            "item_throughput_per_hour": 50 + i * 3.0,
            "average_duration": 80.0 - i * 2.0,
            "collision_avoided": 0,
        }
        fitness = {o.key: o.fitness_from(metrics, None) for o in objectives}
        opt.tell([{"parameters": genome, "metrics": metrics, "fitness": fitness, "violations": []}])
    opt.current_generation = opt.generations
    front = opt.get_pareto_front()
    assert front, "Pareto Front 不应为空"
    # 支配性检查：front 中不应互相支配
    dirs = ["max", "min"]
    values = [[f["fitness"].get("item_throughput", 0), f["fitness"].get("order_cycle_time", 0)] for f in front]
    ranks = non_dominated_rank(values, dirs)
    assert all(r == 0 for r, _ in ranks)


def test_headless_simulation_runs_independently():
    """Test 7/8：每 Candidate 真实 Headless Simulation，不同参数不同指标。"""
    db = SessionLocal()
    try:
        run = build_test_run(42, 10)
        db.add(run)
        db.flush()
        from app.models import EvolutionExperiment
        exp = EvolutionExperiment(
            id="exp-test-headless", project_id="proj-test", baseline_run_id=run.id,
            status="DRAFT", optimizer="NSGA2", mode="FAST", population_size=8, generations=1,
        )
        db.add(exp)
        db.commit()
        m1 = headless_simulate(db, exp, {"speed": 1.2, "distance_weight": 0.6, "battery_weight": 2.5, "charge_threshold": 24}, 42)
        m2 = headless_simulate(db, exp, {"speed": 2.0, "distance_weight": 1.6, "battery_weight": 0.6, "charge_threshold": 12}, 42)
        assert "item_throughput_per_hour" in m1
        assert "order_completion_rate" in m1
        assert "arm_utilization_rate" in m1
        assert m1["item_throughput_per_hour"] != m2["item_throughput_per_hour"] or m1["average_duration"] != m2["average_duration"]
    finally:
        db.close()


def test_constraint_violation_invalid():
    """Test 9：安全约束违反 → Candidate Invalid。"""
    objectives = [Objective("item_throughput", "max", 1.0)]
    constraints = build_constraints([{"key": "collision_free", "op": "eq", "value": 0, "hard": True}])
    metrics = {"item_throughput_per_hour": 100, "collision_count": 1}  # 发生碰撞
    assert any(c.violated(metrics) for c in constraints)
    # 避让次数（collision_avoided）不是碰撞 → 不违反
    metrics2 = {"item_throughput_per_hour": 100, "collision_avoided": 15, "collision_count": 0}
    assert not any(c.violated(metrics2) for c in constraints)


def test_objectives_build():
    objs = build_objectives("BALANCED")
    assert len(objs) >= 3
    objs2 = build_objectives("CUSTOM", [{"key": "item_throughput", "direction": "max", "weight": 1.0}])
    assert objs2[0].key == "item_throughput"


def test_rule_advisor_fallback():
    """Test 5：无 AI → 规则顾问完整可用。"""
    advisor = get_ai_advisor()
    result = advisor.analyze_baseline(
        {"item_throughput_per_hour": 60, "order_completion_rate": 0.5, "congestion_count": 30},
        [], {}, {},
    )
    assert result["summary"]
    assert result["recommended_objectives"]
    assert result["recommended_variables"]
    explain = advisor.explain_candidate(
        {"parameters": {"speed": 1.9}, "metrics": {"item_throughput_per_hour": 80, "average_duration": 40}},
        {"item_throughput_per_hour": 60, "average_duration": 50},
        [{"key": "item_throughput", "direction": "max"}],
    )
    assert explain["why_improves"]


def test_strategy_apply_creates_v2_without_overwriting_v1():
    """Test 12/13：Apply 创建 V2，V1 不覆盖。"""
    db = SessionLocal()
    try:
        run = build_test_run(43, 10)
        db.add(run)
        db.flush()
        # 已有 V1 ACTIVE
        v1 = StrategyVersion(
            id="sv-v1", project_id="proj-test", name="V1", version=1,
            parameters={"speed": 1.55}, status="ACTIVE", metrics={},
        )
        db.add(v1)
        exp = EvolutionExperiment(
            id="exp-test-apply", project_id="proj-test", baseline_run_id=run.id,
            status="COMPLETED", optimizer="NSGA2", mode="FAST", population_size=8, generations=1,
        )
        db.add(exp)
        cand = EvolutionCandidate(
            id="cand-1", experiment_id=exp.id, generation=1,
            parameters={"speed": 1.9, "distance_weight": 1.2}, status="VALID",
            metrics={"item_throughput_per_hour": 90},
        )
        db.add(cand)
        db.commit()
        manager = EvolutionManager(db)
        v2 = manager.apply_candidate(exp, "cand-1", "进化 V2")
        assert v2.version == 2
        assert v2.parent_version_id == v1.id
        # V1 变为 VALIDATED（不覆盖）
        db.refresh(v1)
        assert v1.status == "VALIDATED"
        # 回滚（Test 16）
        manager.rollback("proj-test", v1.id)
        db.refresh(v1)
        assert v1.status == "ACTIVE"
    finally:
        db.close()


def test_experiment_history_preserved():
    """Test 17/18：历史保留。"""
    db = SessionLocal()
    try:
        history = EvolutionManager(db).history("proj-test")
        assert isinstance(history, list)
        assert any(h["id"] == "exp-test-apply" for h in history)
    finally:
        db.close()
