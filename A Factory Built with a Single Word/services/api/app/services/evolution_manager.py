"""EvolutionManager：实验生命周期 + Candidate 执行（Headless Simulation）+ Pareto + 推荐 + 应用/验证/回滚。

所有 Candidate 指标来自 Simulation Engine（headless），禁止 Mock。
"""

from __future__ import annotations

import json
import random
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.database import new_id
from app.models import (
    AIAnalysisRecord,
    EvolutionCandidate,
    EvolutionExperiment,
    EvolutionSnapshot,
    SimulationRun,
    StrategyVersion,
)
from app.services.ai_advisor import get_ai_advisor
from app.services.evolution_optim import (
    Objective,
    build_constraints,
    build_objectives,
    non_dominated_rank,
    run_diagnosis,
    NSGA2Optimizer,
    RandomSearchOptimizer,
    VARIABLE_SPACE,
)
from app.services.simulation import simulation_service
from app.services.runtime_scheduler import persist_runtime, persist_tick

EXPERIMENT_STATUSES = ["DRAFT", "READY", "RUNNING", "PAUSED", "COMPLETED", "FAILED", "CANCELLED"]
CANDIDATE_STATUSES = ["CREATED", "QUEUED", "SIMULATING", "EVALUATING", "VALID", "INVALID", "FAILED", "SELECTED"]


def _utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def genome_key(genome: dict[str, float]) -> str:
    """稳定基因组 key（多 seed 聚合分组用）。"""
    return json.dumps({k: round(float(v), 4) for k, v in sorted(genome.items())}, sort_keys=True)


# ============================================================
# Headless Simulation Worker
# ============================================================

def headless_simulate(db: Session, experiment: EvolutionExperiment, parameters: dict[str, float], seed: int,
                      baseline_config: dict[str, Any] | None = None) -> dict[str, Any]:
    """Headless 模式：基于 baseline run 的场景/订单快照 + 候选策略参数，独立 runtime 加速仿真。

    - 不启动 Three / WebGL / UI Store
    - 每个 Candidate 独立 runtime（不污染 activeRun）
    - 同场景 / 同订单集 / 同 seed 公平比较
    - 使用 SimulationClock（_advance 的 runtime["time"]）
    """
    if baseline_config is None:
        baseline_run = db.get(SimulationRun, experiment.baseline_run_id)
        if baseline_run is None:
            raise ValueError("Baseline Run 不存在")
        from app.services.runtime_scheduler import hydrate_runtime

        hydrate_runtime(db, baseline_run)
        baseline_config = deepcopy(baseline_run.config or {})
    config = baseline_config
    # 从持久化 runtime 恢复初始快照（orders/inventory/scene 固定）
    runtime = deepcopy(config.get("runtime_snapshot")) or deepcopy(config.get("initial_runtime_snapshot"))
    if not runtime:
        raise ValueError("Baseline Run 无 runtime 快照")
    # 重置为初始状态（同一订单集 + 同一 seed）
    initial = deepcopy(config.get("initial_runtime_snapshot")) or runtime
    runtime = deepcopy(initial)
    runtime["time"] = 0.0
    runtime["last_elapsed"] = 0
    runtime["_strategy"] = parameters

    # 策略参数注入（引擎消费的键）
    strategy = {
        "speed": float(parameters.get("speed", 1.55)),
        "distance_weight": float(parameters.get("agv_distance_weight", parameters.get("distance_weight", 1.0))),
        "battery_weight": float(parameters.get("agv_battery_weight", 2.0)),
        "charge_threshold": float(parameters.get("charge_threshold", 18.0)),
    }

    mode_horizon = {"FAST": 180, "STANDARD": 420, "DEEP": 900}
    max_seconds = mode_horizon.get(str(getattr(experiment, "mode", "FAST")).upper(), 180)
    for _ in range(max_seconds):
        simulation_service._advance(runtime, 1.0, strategy)
        orders = runtime.get("orders", [])
        if orders and all(o["status"] == "COMPLETED" for o in orders):
            break
        if not orders and all(t["status"] == "completed" for t in runtime.get("tasks", [])):
            break
    metrics = simulation_service._metrics(runtime)

    # 补充分组指标（fitness 需要）
    arms = runtime.get("workcells", {}).get("arms", {})
    arm_loads = [a.get("unload_count", 0) + a.get("load_count", 0) for a in arms.values()]
    balance = 1.0
    if len(arm_loads) >= 2 and max(arm_loads) > 0:
        balance = min(arm_loads) / max(arm_loads)
    metrics["arm_load_balance"] = round(balance, 3)
    metrics["max_workcell_queue"] = max(
        (len(wc.get("queue", [])) for wc in runtime.get("workcells", {}).get("workcells", {}).values()),
        default=0,
    )
    released = int(metrics.get("orders_released", 0))
    metrics["order_timeout_rate"] = 0.0  # V1 无超时统计，默认 0
    metrics["deadlock_active_count"] = 0  # 引擎自动检测并解决死锁 → 无持续死锁
    metrics["_simulation_time"] = float(runtime["time"])
    return metrics


class EvolutionManager:
    """方案进化管理器：创建/诊断/目标/搜索/候选执行/推荐/应用/验证/回滚。"""

    def __init__(self, db: Session):
        self.db = db

    # ============ 创建实验 ============

    def create_experiment(self, project_id: str, baseline_run_id: str, scenario_id: str = "",
                          mode: str = "FAST", optimizer: str = "NSGA2", intent_text: str = "",
                          seeds: int = 1) -> EvolutionExperiment:
        baseline_run = self.db.get(SimulationRun, baseline_run_id)
        if baseline_run is None:
            raise ValueError("Baseline Run 不存在")
        # 基线策略：当前 ACTIVE 策略或默认
        active = (
            self.db.query(StrategyVersion)
            .filter(StrategyVersion.project_id == project_id, StrategyVersion.status == "ACTIVE")
            .order_by(StrategyVersion.version.desc())
            .first()
        )
        mode_cfg = {"FAST": (8, 3), "STANDARD": (20, 8), "DEEP": (40, 15)}.get(mode, (8, 3))
        exp = EvolutionExperiment(
            id=new_id(),
            project_id=project_id,
            scenario_id=scenario_id or baseline_run.scenario_id or "",
            baseline_run_id=baseline_run_id,
            baseline_strategy_id=active.id if active else None,
            status="DRAFT",
            optimizer=optimizer,
            mode=mode,
            population_size=mode_cfg[0],
            generations=mode_cfg[1],
            seeds=max(1, int(seeds)),
            intent_text=intent_text,
        )
        self.db.add(exp)
        self.db.commit()
        self.db.refresh(exp)
        return exp

    # ============ 快照 / 诊断 ============

    def create_snapshot(self, exp: EvolutionExperiment, kind: str = "baseline") -> dict[str, Any]:
        """从 baseline run 生成 MetricsSnapshot（统一 MetricsEngine，禁止第二套数字）。"""
        baseline_run = self.db.get(SimulationRun, exp.baseline_run_id)
        if baseline_run is None:
            raise ValueError("Baseline Run 不存在")
        from app.services.runtime_scheduler import hydrate_runtime

        hydrate_runtime(self.db, baseline_run)
        runtime = (baseline_run.config or {}).get("runtime_snapshot", {})
        metrics = simulation_service._metrics(runtime)
        # 补充 agent 视角（全部派生自 metrics）
        agent_metrics = {
            "warehouse": {
                "released_orders": metrics.get("orders_released", 0),
                "completed_orders": metrics.get("orders_completed", 0),
                "inventory_units": metrics.get("total_inventory", 0),
                "outbound_units": metrics.get("shipped_units", 0),
                "throughput": metrics.get("item_throughput_per_hour", 0),
            },
            "operation": {
                "robot_busy": metrics.get("arm_busy_count", 0),
                "robot_total": metrics.get("arm_total_count", 0),
                "load_count": metrics.get("arm_load_count", 0),
                "unload_count": metrics.get("arm_unload_count", 0),
                "robot_utilization": metrics.get("arm_utilization_rate", 0),
            },
            "navigation": {
                "congestion": metrics.get("congestion_count", 0),
                "replanning": metrics.get("replanning_count", 0),
                "workcell_waiting": metrics.get("workcell_waiting_count", 0),
            },
            "energy": {"avg_battery": metrics.get("avg_battery", 0), "energy": metrics.get("energy", 0)},
            "safety": {"deadlock": metrics.get("deadlock_count", 0)},
        }
        snap = EvolutionSnapshot(
            id=new_id(),
            experiment_id=exp.id,
            run_id=exp.baseline_run_id,
            kind=kind,
            simulation_time=float(runtime.get("time", 0)),
            metrics=metrics,
            agent_metrics=agent_metrics,
        )
        self.db.add(snap)
        exp.baseline_snapshot = {"metrics": metrics, "agent_metrics": agent_metrics, "simulation_time": snap.simulation_time}
        self.db.commit()
        return {"snapshot_id": snap.id, "metrics": metrics, "agent_metrics": agent_metrics}

    def diagnose(self, exp: EvolutionExperiment) -> list[dict[str, Any]]:
        """确定性诊断（DiagnosticRuleEngine）。"""
        metrics = exp.baseline_snapshot.get("metrics", {})
        if not metrics:
            metrics = self.create_snapshot(exp)["metrics"]
        findings = run_diagnosis(metrics)
        exp.diagnosis = findings
        self.db.commit()
        return findings

    # ============ 目标 / 变量 ============

    def set_objectives(self, exp: EvolutionExperiment, preset: str = "BALANCED",
                       custom: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
        objectives = build_objectives(preset, custom)
        exp.objectives = [{"key": o.key, "direction": o.direction, "weight": o.weight} for o in objectives]
        self.db.commit()
        return exp.objectives

    def set_constraints(self, exp: EvolutionExperiment, raw: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
        constraints = build_constraints(raw)
        exp.constraints = [{"key": c.key, "op": c.op, "value": c.value, "hard": c.hard} for c in constraints]
        self.db.commit()
        return exp.constraints

    def set_variables(self, exp: EvolutionExperiment, variables: list[str] | None, fixed: dict[str, Any] | None = None) -> list[str]:
        # V1：只允许策略参数变量（Layout 变量预留 V2）
        valid = [v for v in (variables or []) if v in VARIABLE_SPACE]
        if not valid:
            valid = list(VARIABLE_SPACE.keys())
        exp.variables = valid
        exp.fixed_variables = fixed or {}
        # 固定变量 → 从搜索空间移除（锁定默认值）
        if fixed:
            exp.variables = [v for v in valid if not fixed.get(v)]
        self.db.commit()
        return exp.variables

    # ============ 搜索执行 ============

    def run_search(self, exp: EvolutionExperiment, progress_cb=None) -> None:
        """执行优化：NSGA-II / Random 多代循环，每候选 Headless Simulation。"""
        if exp.status not in {"DRAFT", "READY", "PAUSED"}:
            raise ValueError(f"实验状态 {exp.status} 不允许开始搜索")
        exp.status = "RUNNING"
        exp.started_at = _utcnow()
        self.db.commit()
        try:
            self._run_search_inner(exp, progress_cb)
        except Exception as exc:  # noqa: BLE001  # 搜索异常 → 实验 FAILED（不卡 RUNNING）
            exp.status = "FAILED"
            exp.completed_at = _utcnow()
            self.db.commit()
            raise

    def _run_search_inner(self, exp: EvolutionExperiment, progress_cb=None) -> None:

        objectives = build_objectives("CUSTOM", exp.objectives)
        constraints = build_constraints(exp.constraints)
        variables = list(exp.variables or VARIABLE_SPACE.keys())
        baseline = exp.baseline_snapshot.get("metrics", {})
        # 预取 baseline config（先 hydrate 运行态快照；线程池内不访问 db session —— SQLite 线程安全）
        baseline_run = self.db.get(SimulationRun, exp.baseline_run_id)
        if baseline_run is None:
            raise ValueError("Baseline Run 不存在")
        from app.services.runtime_scheduler import hydrate_runtime

        hydrate_runtime(self.db, baseline_run)
        baseline_config = deepcopy(baseline_run.config or {})
        base_seed = int(baseline_config.get("random_seed", 42))

        optimizer_cls = NSGA2Optimizer if exp.optimizer == "NSGA2" else RandomSearchOptimizer
        optimizer = optimizer_cls(
            variables, objectives, constraints,
            population_size=exp.population_size, generations=exp.generations,
            seed=base_seed,
        )

        max_workers = min(4, exp.population_size)

        while not optimizer.is_finished():
            genomes = optimizer.ask()
            if not genomes:
                break
            # 记录候选（CREATED → SIMULATING）
            candidate_objs: list[EvolutionCandidate] = []
            for gen_index, genome in enumerate(genomes):
                cand = EvolutionCandidate(
                    id=new_id(), experiment_id=exp.id,
                    generation=exp.current_generation + 1,
                    parameters=deepcopy(genome), status="QUEUED",
                )
                self.db.add(cand)
                candidate_objs.append(cand)
            self.db.commit()

            # 并行 Headless Simulation（每候选独立 runtime，线程内零 db 访问；
            # 多 seed：seeds>1 时取均值作为候选指标，并记录方差用于鲁棒性评估）
            num_seeds = max(1, int(exp.seeds or 1))
            results: list[dict[str, Any]] = []
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = {
                    executor.submit(
                        headless_simulate, self.db, exp, genome,
                        base_seed + idx * 7 + exp.current_generation * 131 + seed_offset,
                        baseline_config,
                    ): (genome, cand, seed_offset)
                    for idx, (genome, cand) in enumerate(zip(genomes, candidate_objs))
                    for seed_offset in range(num_seeds)
                }
                collected: dict[str, dict[str, Any]] = {genome_key(genome): {"genome": genome, "cand": cand, "samples": []} for genome, cand in zip(genomes, candidate_objs)}
                for future in as_completed(futures):
                    genome, cand, _ = futures[future]
                    try:
                        metrics = future.result()
                        collected[genome_key(genome)]["samples"].append(metrics)
                    except Exception as exc:  # noqa: BLE001  # 单候选失败不影响其他
                        cand.status = "FAILED"
                        cand.reason = str(exc)[:500]
                        self.db.commit()
                for entry in collected.values():
                    cand = entry["cand"]
                    samples = entry["samples"]
                    if not samples:
                        results.append({"parameters": entry["genome"], "metrics": {}, "fitness": {}, "violations": ["SIM_FAILED"]})
                        continue
                    # 多 seed 聚合：仅数值字段取均值 + 方差
                    numeric_keys = [
                        k for k in samples[0].keys()
                        if isinstance(samples[0].get(k), (int, float)) and not isinstance(samples[0].get(k), bool)
                    ]
                    metrics = {
                        k: round(sum(float(s.get(k, 0) or 0) for s in samples) / len(samples), 4)
                        for k in numeric_keys if k not in {"_simulation_time"}
                    }
                    if len(samples) > 1:
                        metrics["_metric_std"] = {
                            k: round(
                                (sum((float(s.get(k, 0) or 0) - metrics[k]) ** 2 for s in samples) / len(samples)) ** 0.5,
                                3,
                            )
                            for k in ("item_throughput_per_hour", "average_duration", "congestion_count")
                            if k in metrics
                        }
                    metrics["_seed_count"] = len(samples)
                    # Fitness（多目标归一化）
                    fitness = {}
                    for obj in objectives:
                        fitness[obj.key] = obj.fitness_from(metrics, baseline)
                    # 约束校验（任一 seed 违反硬约束 → INVALID）
                    violations: list[str] = []
                    hard_violated = False
                    for sample in samples:
                        sample_violations = [c.key for c in constraints if c.violated(sample)]
                        violations = list(dict.fromkeys([*violations, *sample_violations]))
                        if any(c.hard and c.key in sample_violations for c in constraints):
                            hard_violated = True
                    cand.metrics = metrics
                    cand.fitness = {k: round(v, 4) for k, v in fitness.items()}
                    cand.constraint_violations = violations
                    cand.status = "INVALID" if hard_violated else "VALID"
                    cand.reason = "违反硬约束" if hard_violated else ""
                    results.append({"parameters": entry["genome"], "metrics": metrics, "fitness": fitness, "violations": violations})
                    self.db.commit()

            optimizer.tell(results)
            exp.current_generation += 1
            if progress_cb:
                progress_cb(exp.current_generation, exp.generations, len(results))
            self.db.commit()

        # Pareto 排名
        self._apply_pareto(exp)
        exp.status = "COMPLETED"
        exp.completed_at = _utcnow()
        self.db.commit()

    def _apply_pareto(self, exp: EvolutionExperiment) -> None:
        candidates = (
            self.db.query(EvolutionCandidate)
            .filter(EvolutionCandidate.experiment_id == exp.id, EvolutionCandidate.status == "VALID")
            .all()
        )
        if not candidates:
            return
        objectives = build_objectives("CUSTOM", exp.objectives)
        dirs = [o.direction for o in objectives]
        values = [
            [float(c.fitness.get(o.key, 0) or 0) for o in objectives]
            for c in candidates
        ]
        ranks = non_dominated_rank(values, dirs)
        for cand, (rank, crowd) in zip(candidates, ranks):
            cand.pareto_rank = rank
            cand.crowding_distance = round(crowd, 4) if crowd != float("inf") else 9999.0
        self.db.commit()

    # ============ 推荐 ============

    def recommend(self, exp: EvolutionExperiment) -> dict[str, Any]:
        """自动选三套推荐：Performance / Balanced / Energy（均来自 Pareto Front）。"""
        candidates = (
            self.db.query(EvolutionCandidate)
            .filter(EvolutionCandidate.experiment_id == exp.id, EvolutionCandidate.status == "VALID")
            .all()
        )
        pareto = [c for c in candidates if c.pareto_rank == 0]
        if not pareto:
            pareto = candidates[:5]
        if not pareto:
            return {"recommendations": [], "note": "无有效候选"}

        def metric(c: EvolutionCandidate, key: str) -> float:
            return float(c.metrics.get(key, 0) or 0)

        perf = max(pareto, key=lambda c: metric(c, "item_throughput_per_hour"))
        balanced = min(pareto, key=lambda c: abs(metric(c, "item_throughput_per_hour") - metric(c, "average_duration") * 0.5))
        energy = min(pareto, key=lambda c: metric(c, "energy_per_completed_order"))

        picks = [
            {"kind": "Performance", "candidate": perf, "rationale": "吞吐量最高"},
            {"kind": "Balanced", "candidate": balanced, "rationale": "吞吐与周期均衡"},
            {"kind": "Energy", "candidate": energy, "rationale": "单位订单能耗最低"},
        ]
        recommendations = []
        for pick in picks:
            cand = pick["candidate"]
            base = exp.baseline_snapshot.get("metrics", {})
            bt = float(base.get("item_throughput_per_hour", 0) or 0)
            nt = metric(cand, "item_throughput_per_hour")
            bc = float(base.get("congestion_count", 0) or 0)
            nc = metric(cand, "congestion_count")
            rec_item = {
                "kind": pick["kind"],
                "candidate_id": cand.id,
                "rationale": pick["rationale"],
                "parameters": cand.parameters,
                "metrics": cand.metrics,
                "fitness": cand.fitness,
                "throughput_delta": round((nt - bt) / max(bt, 0.01) * 100, 1),
            }
            # 基线为 0 → 拥堵变化显示绝对值（避免除零 20000%）
            if bc > 0:
                rec_item["congestion_delta"] = round((nc - bc) / bc * 100, 1)
            else:
                rec_item["congestion_delta"] = f"{nc:+.1f} 次" if nc > 0 else "0"
            recommendations.append(rec_item)
        # 选中第一套
        top = recommendations[0]
        top_cand = next(c for c in pareto if c.id == top["candidate_id"])
        top_cand.status = "SELECTED"
        self.db.commit()
        return {"recommendations": recommendations, "note": "推荐方案均来自 Pareto Front（非支配集）"}

    # ============ 应用 / 验证 / 回滚 ============

    def apply_candidate(self, exp: EvolutionExperiment, candidate_id: str, name: str = "进化方案") -> StrategyVersion:
        """应用候选 → 创建 StrategyVersion V(n+1)（不覆盖当前版本）。"""
        cand = self.db.get(EvolutionCandidate, candidate_id)
        if cand is None or cand.experiment_id != exp.id:
            raise ValueError("候选不存在")
        project_id = exp.project_id
        current_max = (
            self.db.query(StrategyVersion)
            .filter(StrategyVersion.project_id == project_id)
            .order_by(StrategyVersion.version.desc())
            .first()
        )
        new_version = (current_max.version + 1) if current_max else 1
        parent_id = current_max.id if current_max else None
        version = StrategyVersion(
            id=new_id(),
            project_id=project_id,
            name=name,
            version=new_version,
            parent_version_id=parent_id,
            source_evolution_id=exp.id,
            parameters=deepcopy(cand.parameters),
            status="DRAFT",
            metrics=deepcopy(cand.metrics),
        )
        self.db.add(version)
        # 旧 ACTIVE → VALIDATED（不覆盖）
        for old in self.db.query(StrategyVersion).filter(
            StrategyVersion.project_id == project_id, StrategyVersion.status == "ACTIVE"
        ).all():
            old.status = "VALIDATED"
        self.db.commit()
        self.db.refresh(version)
        return version

    def activate_strategy(self, version_id: str) -> StrategyVersion:
        version = self.db.get(StrategyVersion, version_id)
        if version is None:
            raise ValueError("策略不存在")
        for old in self.db.query(StrategyVersion).filter(
            StrategyVersion.project_id == version.project_id, StrategyVersion.status == "ACTIVE"
        ).all():
            old.status = "VALIDATED"
        version.status = "ACTIVE"
        version.activated_at = _utcnow()
        self.db.commit()
        self.db.refresh(version)
        return version

    def rollback(self, project_id: str, version_id: str) -> StrategyVersion:
        """回滚到指定版本（策略树保留，不删除）。"""
        target = self.db.get(StrategyVersion, version_id)
        if target is None or target.project_id != project_id:
            raise ValueError("策略不存在")
        return self.activate_strategy(version_id)

    def verify_strategy(self, project_id: str, version_id: str, scenario_id: str, run_payload: dict[str, Any]) -> SimulationRun:
        """应用并验证：创建 SimulationRun B（使用 Strategy V2 参数），headless 跑完返回。"""
        version = self.db.get(StrategyVersion, version_id)
        if version is None or version.project_id != project_id:
            raise ValueError("策略不存在")
        from app.models import Scenario

        scenario = self.db.get(Scenario, scenario_id)
        params = version.parameters
        payload = run_payload
        run = simulation_service.create(
            payload,
            scenario_data=scenario.data if scenario else None,
            scenario_version=1,
        )
        # 注入策略参数（V2）
        config = run.config or {}
        runtime = config.get("runtime_snapshot") or {}
        runtime["_strategy"] = params
        config["strategy_version_id"] = version.id
        run.config = config
        # Headless 验证
        metrics = headless_simulate(self.db, type("E", (), {"baseline_run_id": run.id})(), params, int(run_payload.get("random_seed", 42)))
        run.metrics = metrics
        run.status = "completed"
        self.db.add(run)
        self.db.commit()
        self.db.refresh(run)
        return run

    # ============ 历史 ============

    def history(self, project_id: str) -> list[dict[str, Any]]:
        experiments = (
            self.db.query(EvolutionExperiment)
            .filter(EvolutionExperiment.project_id == project_id)
            .order_by(EvolutionExperiment.created_at.desc())
            .limit(50)
            .all()
        )
        result = []
        for exp in experiments:
            selected = (
                self.db.query(EvolutionCandidate)
                .filter(EvolutionCandidate.experiment_id == exp.id, EvolutionCandidate.status == "SELECTED")
                .first()
            )
            base = exp.baseline_snapshot.get("metrics", {})
            bt = float(base.get("item_throughput_per_hour", 0) or 0)
            nt = float((selected.metrics if selected else {}).get("item_throughput_per_hour", 0) or 0)
            delta = round((nt - bt) / max(bt, 0.01) * 100, 1) if selected else None
            result.append({
                "id": exp.id,
                "status": exp.status,
                "optimizer": exp.optimizer,
                "mode": exp.mode,
                "generations": exp.generations,
                "current_generation": exp.current_generation,
                "baseline_run_id": exp.baseline_run_id,
                "baseline_strategy_id": exp.baseline_strategy_id,
                "created_at": exp.created_at.isoformat() if exp.created_at else None,
                "completed_at": exp.completed_at.isoformat() if exp.completed_at else None,
                "candidate_count": self.db.query(EvolutionCandidate).filter(EvolutionCandidate.experiment_id == exp.id).count(),
                "selected_throughput": nt if selected else None,
                "throughput_delta": delta,
            })
        return result

    # ============ AI 记录 ============

    def record_ai(self, exp: EvolutionExperiment, kind: str, provider: str, input_summary: dict[str, Any], output: dict[str, Any]) -> None:
        self.db.add(AIAnalysisRecord(
            id=new_id(), experiment_id=exp.id, kind=kind, provider=provider,
            input_summary=input_summary, output=output,
        ))
        self.db.commit()


# 便捷单例（请求级 db 由路由注入，这里仅提供纯函数入口）
def run_experiment_sync(db: Session, experiment_id: str) -> None:
    exp = db.get(EvolutionExperiment, experiment_id)
    if exp is None:
        raise ValueError("实验不存在")
    manager = EvolutionManager(db)
    manager.run_search(exp)
