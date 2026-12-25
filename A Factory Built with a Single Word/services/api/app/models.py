from __future__ import annotations

from datetime import UTC, datetime


def _utcnow() -> datetime:
    """Naive UTC now — replaces deprecated datetime.utcnow (SQLite stores naive)."""
    return datetime.now(UTC).replace(tzinfo=None)


def utcnow() -> datetime:
    """Naive UTC now — replaces deprecated datetime.utcnow (SQLite stores naive)."""
    return datetime.now(UTC).replace(tzinfo=None)


from sqlalchemy import JSON, DateTime, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base, new_id


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120), index=True)
    requirement: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(32), default="draft")
    active_scene_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ProjectRequestKey(Base):
    __tablename__ = "project_request_keys"
    __table_args__ = (
        UniqueConstraint("user_id", "request_key", name="uq_project_request_user_key"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    request_key: Mapped[str] = mapped_column(String(128))
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class ScenarioRequestKey(Base):
    __tablename__ = "scenario_request_keys"
    __table_args__ = (
        UniqueConstraint("user_id", "request_key", name="uq_scenario_request_user_key"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    request_key: Mapped[str] = mapped_column(String(128))
    scenario_id: Mapped[str] = mapped_column(String(36), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class Template(Base):
    __tablename__ = "templates"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    category: Mapped[str] = mapped_column(String(32), index=True)
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    cover: Mapped[str] = mapped_column(String(64), default="warehouse")
    industry: Mapped[str] = mapped_column(String(64), default="通用")
    difficulty: Mapped[str] = mapped_column(String(16), default="easy")
    downloads: Mapped[int] = mapped_column(default=0)
    views: Mapped[int] = mapped_column(default=0)
    updated_at: Mapped[str] = mapped_column(String(10))
    scenario: Mapped[dict] = mapped_column(JSON, default=dict)
    # Applicability profile is deliberately data-driven so a template can be
    # ranked against the active project without encoding industry rules in UI.
    profile: Mapped[dict] = mapped_column(JSON, default=dict)
    quality_score: Mapped[int] = mapped_column(default=60)
    published: Mapped[bool] = mapped_column(default=True, index=True)


class TemplateEvent(Base):
    __tablename__ = "template_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    template_id: Mapped[str] = mapped_column(String(64), index=True)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    project_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(24), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)


class GenerationJob(Base):
    __tablename__ = "generation_jobs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    project_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    requirement: Mapped[str] = mapped_column(Text)
    source_files: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(24), default="analyzed", index=True)
    analysis: Mapped[dict] = mapped_column(JSON, default=dict)
    candidates: Mapped[list] = mapped_column(JSON, default=list)
    selected_candidate_id: Mapped[str | None] = mapped_column(String(96), nullable=True, index=True)
    scenario_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


class ResourceCase(Base):
    __tablename__ = "resource_cases"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    title: Mapped[str] = mapped_column(String(160), index=True)
    description: Mapped[str] = mapped_column(Text)
    cover: Mapped[str] = mapped_column(String(64), default="warehouse")
    industry: Mapped[str] = mapped_column(String(64), default="通用仓储", index=True)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    published: Mapped[bool] = mapped_column(default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class LearningResource(Base):
    __tablename__ = "learning_resources"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    title: Mapped[str] = mapped_column(String(160), index=True)
    description: Mapped[str] = mapped_column(Text)
    progress: Mapped[int] = mapped_column(default=0)
    sort_order: Mapped[int] = mapped_column(default=0, index=True)
    published: Mapped[bool] = mapped_column(default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class Scenario(Base):
    __tablename__ = "scenarios"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    name: Mapped[str] = mapped_column(String(120))
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)
    # 上游追溯：场景基于哪次需求分析/候选方案生成（P0-9 版本关系反向链路）
    generation_job_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    analysis_version: Mapped[int] = mapped_column(default=1)
    # 服务端唯一路网（P0-5）：编辑器保存时由后端重建，仿真 A* 只消费此图
    navigation_graph: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # 物理尺度元数据（P0-6）：editor_to_meter 等转换系数
    physical_units: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Blueprint 溯源（Phase C）：场景由哪版方案编译而来（版本链追溯）
    blueprint_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    blueprint_hash: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)


class ScenarioVersion(Base):
    __tablename__ = "scenario_versions"
    __table_args__ = (UniqueConstraint("scenario_id", "version", name="uq_scenario_version"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    scenario_id: Mapped[str] = mapped_column(String(36), index=True)
    version: Mapped[int] = mapped_column(index=True)
    name: Mapped[str] = mapped_column(String(120))
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class SimulationRun(Base):
    __tablename__ = "simulation_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    scenario_id: Mapped[str] = mapped_column(String(36), index=True)
    status: Mapped[str] = mapped_column(String(32), default="created")
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    events: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class SimulationSnapshot(Base):
    """An immutable, queryable checkpoint produced by the authoritative runtime."""

    __tablename__ = "simulation_snapshots"
    __table_args__ = (
        UniqueConstraint("simulation_id", "elapsed", name="uq_simulation_snapshot_elapsed"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    simulation_id: Mapped[str] = mapped_column(String(36), index=True)
    elapsed: Mapped[int] = mapped_column(index=True)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    task_summary: Mapped[dict] = mapped_column(JSON, default=dict)
    runtime: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)


class SimulationTaskRecord(Base):
    """Current task projection. Runtime JSON remains the engine state; this is for UI/querying."""

    __tablename__ = "simulation_task_records"
    __table_args__ = (
        UniqueConstraint("simulation_id", "task_id", name="uq_simulation_task_record"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    simulation_id: Mapped[str] = mapped_column(String(36), index=True)
    task_id: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), index=True)
    assigned_robot: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow, onupdate=_utcnow, index=True
    )


class SimulationCargoRecord(Base):
    """Current cargo projection, allowing traceability without parsing a run JSON blob."""

    __tablename__ = "simulation_cargo_records"
    __table_args__ = (
        UniqueConstraint("simulation_id", "cargo_id", name="uq_simulation_cargo_record"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    simulation_id: Mapped[str] = mapped_column(String(36), index=True)
    cargo_id: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), index=True)
    location_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow, onupdate=_utcnow, index=True
    )


class SimulationRuntimeLease(Base):
    """Database-backed lease preventing multiple API workers from ticking one run."""

    __tablename__ = "simulation_runtime_leases"
    simulation_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(64), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


class SimulationRuntimeState(Base):
    """Single mutable engine state; run.config only stores reproducible configuration."""

    __tablename__ = "simulation_runtime_states"
    simulation_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    runtime: Mapped[dict] = mapped_column(JSON, default=dict)
    initial_runtime: Mapped[dict] = mapped_column(JSON, default=dict)
    revision: Mapped[int] = mapped_column(default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow, onupdate=_utcnow, index=True
    )


class SimulationEventRecord(Base):
    __tablename__ = "simulation_event_records"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    simulation_id: Mapped[str] = mapped_column(String(36), index=True)
    elapsed: Mapped[int] = mapped_column(default=0, index=True)
    event_type: Mapped[str] = mapped_column(String(48), index=True)
    severity: Mapped[str] = mapped_column(String(24), default="info", index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)


class Evolution(Base):
    __tablename__ = "evolutions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    simulation_id: Mapped[str] = mapped_column(String(36), index=True)
    diagnosis: Mapped[list] = mapped_column(JSON, default=list)
    baseline_metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    optimized_metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    applied_scenario_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class TaskPlan(Base):
    """仿真前预规划摘要（任务数/资源/依赖概要，供用户审阅后再启动）。

    轻量版 TaskPlan：仿真创建时基于订单集生成规划概览；
    完整 DAG/甘特图/资源时间轴属于后续 P1 迭代。
    """

    __tablename__ = "task_plans"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    simulation_id: Mapped[str] = mapped_column(String(36), index=True)
    version: Mapped[int] = mapped_column(default=1)
    status: Mapped[str] = mapped_column(String(24), default="DRAFT")  # DRAFT/REVIEWED/EXECUTING/COMPLETED
    task_count: Mapped[int] = mapped_column(default=0)
    order_count: Mapped[int] = mapped_column(default=0)
    resource_summary: Mapped[dict] = mapped_column(JSON, default=dict)
    dependency_summary: Mapped[dict] = mapped_column(JSON, default=dict)
    planned_metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    source: Mapped[str] = mapped_column(String(32), default="auto")  # auto / user_reviewed
    # 版本化（C1）：当前生效版本号 + 可回滚的版本明细存 task_plan_versions
    current_version: Mapped[int] = mapped_column(default=1)
    revision: Mapped[int] = mapped_column(default=1)  # 乐观锁（P1-15）
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class TaskPlanVersion(Base):
    """TaskPlan 的版本化明细（C1/C2）：逐任务（含依赖/路由/时间窗/资源分配）+ 校验 + 可解释。

    tasks 元素结构：
      {id, order_id, kind(pickup/transport/putaway/receive), sku, qty, weight_kg,
       priority, dependencies[], assigned_agv, agv_required_type(tote/pallet),
       time_window[start,end], workcell, workcell_role, suggested_route{nodes,edges}}
    validation：{status(valid/warning/invalid), issues[{severity,message}]}
    explanations：[{task_id, agv, reason}] —— 为什么预分配给该 AGV
    版本依赖（P1-14）：记录上游版本/订单集哈希，变化后可标记 stale。
    """

    __tablename__ = "task_plan_versions"
    __table_args__ = (UniqueConstraint("plan_id", "version", name="uq_task_plan_version"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    plan_id: Mapped[str] = mapped_column(String(36), index=True)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    simulation_id: Mapped[str] = mapped_column(String(36), index=True)
    version: Mapped[int] = mapped_column(default=1)
    tasks: Mapped[list] = mapped_column(JSON, default=list)
    validation: Mapped[dict] = mapped_column(JSON, default=dict)
    explanations: Mapped[list] = mapped_column(JSON, default=list)
    change_summary: Mapped[str] = mapped_column(String(255), default="")
    source: Mapped[str] = mapped_column(String(32), default="auto")
    # 版本依赖（P1-14）：requirement/analysis/scene/graph/订单集指纹
    requirement_version_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    analysis_version_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    scene_version_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    graph_version_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    order_set_hash: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    revision: Mapped[int] = mapped_column(default=1)
    stale: Mapped[bool] = mapped_column(default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class PlanActivation(Base):
    """计划热切换台账（P0-5）：记录每次切版 from/to/序次/状态，前端可展示切换过程。"""

    __tablename__ = "plan_activations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    plan_id: Mapped[str] = mapped_column(String(36), index=True)
    simulation_id: Mapped[str] = mapped_column(String(36), index=True)
    from_version: Mapped[int] = mapped_column(default=1)
    to_version: Mapped[int] = mapped_column(default=1)
    status: Mapped[str] = mapped_column(String(32), default="CUTOVER_COMPLETE")
    note: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class StrategyVersion(Base):
    __tablename__ = "strategy_versions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    name: Mapped[str] = mapped_column(String(120), default="策略")
    version: Mapped[int] = mapped_column(default=1, index=True)
    parent_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    source_evolution_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    parameters: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(24), default="DRAFT")  # DRAFT/VALIDATED/ACTIVE/ARCHIVED
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class EvolutionExperiment(Base):
    """进化实验：baseline → diagnosis → objectives → search → candidates → pareto → apply。"""

    __tablename__ = "evolution_experiments"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    scenario_id: Mapped[str] = mapped_column(String(36), default="", index=True)
    baseline_run_id: Mapped[str] = mapped_column(String(36), index=True)
    baseline_strategy_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="DRAFT")  # DRAFT/READY/RUNNING/PAUSED/COMPLETED/FAILED/CANCELLED
    optimizer: Mapped[str] = mapped_column(String(32), default="NSGA2")  # NSGA2/RANDOM
    mode: Mapped[str] = mapped_column(String(24), default="FAST")  # FAST/STANDARD/DEEP
    population_size: Mapped[int] = mapped_column(default=8)
    generations: Mapped[int] = mapped_column(default=3)
    current_generation: Mapped[int] = mapped_column(default=0)
    seeds: Mapped[int] = mapped_column(default=1)
    objectives: Mapped[list] = mapped_column(JSON, default=list)
    constraints: Mapped[list] = mapped_column(JSON, default=list)
    variables: Mapped[list] = mapped_column(JSON, default=list)
    fixed_variables: Mapped[dict] = mapped_column(JSON, default=dict)
    intent_text: Mapped[str] = mapped_column(Text, default="")
    diagnosis: Mapped[list] = mapped_column(JSON, default=list)
    baseline_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    ai_summary: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class EvolutionCandidate(Base):
    """进化候选：参数 → Headless Simulation → Metrics → Fitness → Pareto。"""

    __tablename__ = "evolution_candidates"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    experiment_id: Mapped[str] = mapped_column(String(36), index=True)
    generation: Mapped[int] = mapped_column(default=1)
    parameters: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(24), default="CREATED")  # CREATED/QUEUED/SIMULATING/EVALUATING/VALID/INVALID/FAILED/SELECTED
    run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    fitness: Mapped[dict] = mapped_column(JSON, default=dict)
    constraint_violations: Mapped[list] = mapped_column(JSON, default=list)
    pareto_rank: Mapped[int | None] = mapped_column(nullable=True)
    crowding_distance: Mapped[float | None] = mapped_column(nullable=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


class EvolutionSnapshot(Base):
    """进化快照（baseline / provisional snapshot / final snapshot）。"""

    __tablename__ = "evolution_snapshots"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    experiment_id: Mapped[str] = mapped_column(String(36), index=True)
    run_id: Mapped[str] = mapped_column(String(36), index=True)
    kind: Mapped[str] = mapped_column(String(24), default="baseline")  # baseline/provisional/final
    simulation_time: Mapped[float] = mapped_column(default=0.0)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    agent_metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class AIAnalysisRecord(Base):
    """AI 分析记录（intent/diagnosis/explain；AI 只产生建议，不直接写业务数据）。"""

    __tablename__ = "ai_analysis_records"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    experiment_id: Mapped[str] = mapped_column(String(36), index=True)
    kind: Mapped[str] = mapped_column(String(24), default="diagnose")  # intent/diagnose/explain/report
    provider: Mapped[str] = mapped_column(String(24), default="rule")  # rule/llm
    input_summary: Mapped[dict] = mapped_column(JSON, default=dict)
    output: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class AIInvocation(Base):
    """AI 调用审计（Phase B6）：每次 LLM/规则调用都落一条可审计记录。

    覆盖方案第十六条：provider/model/promptVersion/requestHash/responseHash/
    latency/tokens/fallbackReason/schemaValidation——不做无法审计的黑盒结果。
    """

    __tablename__ = "ai_invocations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(32), index=True)  # requirement/blueprint/diagnosis/evolution/report
    provider: Mapped[str] = mapped_column(String(24), default="rule")  # agnes/rule/fake
    model: Mapped[str] = mapped_column(String(64), default="")
    prompt_version: Mapped[str] = mapped_column(String(48), default="")
    request_hash: Mapped[str] = mapped_column(String(32), default="", index=True)
    response_hash: Mapped[str] = mapped_column(String(32), default="")
    latency_ms: Mapped[int] = mapped_column(default=0)
    tokens: Mapped[dict] = mapped_column(JSON, default=dict)  # {prompt, completion, total}
    fallback_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    schema_valid: Mapped[bool] = mapped_column(default=False)
    project_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    run_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    correlation_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    login_name: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(256))
    department: Mapped[str] = mapped_column(String(120), default="未设置")
    role: Mapped[str] = mapped_column(String(32), default="operator")
    avatar: Mapped[str] = mapped_column(Text, default="")
    preferences: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class AuthToken(Base):
    __tablename__ = "auth_tokens"
    token: Mapped[str] = mapped_column(String(128), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    type: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(160))
    content: Mapped[str] = mapped_column(Text)
    read: Mapped[bool] = mapped_column(default=False)
    target_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    action: Mapped[str] = mapped_column(String(64), index=True)
    resource_type: Mapped[str] = mapped_column(String(64), index=True)
    resource_id: Mapped[str] = mapped_column(String(64), index=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)


class ProjectMembership(Base):
    __tablename__ = "project_memberships"
    __table_args__ = (UniqueConstraint("project_id", "user_id", name="uq_project_member"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    role: Mapped[str] = mapped_column(String(24), default="owner")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class ProjectFile(Base):
    __tablename__ = "project_files"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    uploader_id: Mapped[str] = mapped_column(String(36), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    stored_name: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(120), default="application/octet-stream")
    size: Mapped[int] = mapped_column(default=0)
    kind: Mapped[str] = mapped_column(String(32), default="attachment")
    # 内容哈希（溯源/去重，P0-1）；parse_status：parsed / unsupported / failed
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    parse_status: Mapped[str] = mapped_column(String(24), default="unsupported")
    # 软删除（P1-13）：历史分析溯源可读；物理文件由清理任务回收
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"
    token: Mapped[str] = mapped_column(String(128), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    used: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


# ============================================================
# 业务实体层（Phase 1：订单 / 告警）— 全部 project_id 外键
# ============================================================

ORDER_STATUSES = (
    "CREATED",
    "ALLOCATED",
    "PICKING",
    "TRANSPORTING",
    "WAITING_UNLOAD",
    "UNLOADING",
    "PACKING",
    "READY_TO_SHIP",
    "SHIPPED",
    "COMPLETED",
    "BLOCKED",
    "FAILED",
    "CANCELLED",
)


class Order(Base):
    """项目级订单实体（独立于仿真 runtime，跨 Run 持久化）。"""

    __tablename__ = "orders"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    scene_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    order_no: Mapped[str] = mapped_column(String(64), index=True)
    type: Mapped[str] = mapped_column(String(24), default="outbound")  # inbound | outbound
    priority: Mapped[int] = mapped_column(default=3)
    status: Mapped[str] = mapped_column(String(24), default="CREATED", index=True)
    current_stage: Mapped[str] = mapped_column(String(48), default="CREATED")
    sku: Mapped[str] = mapped_column(String(64), default="")
    quantity: Mapped[int] = mapped_column(default=1)
    package_type: Mapped[str] = mapped_column(String(32), default="tote")
    weight: Mapped[float] = mapped_column(default=0.0)
    source_location: Mapped[str] = mapped_column(String(64), default="storage")
    destination: Mapped[str] = mapped_column(String(64), default="outbound")
    deadline: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    reserved_quantity: Mapped[int] = mapped_column(default=0)
    # 溯源（P0-7/D2）：synthetic=1 为仿真自动补齐订单；source=project|simulation_fill
    synthetic: Mapped[bool] = mapped_column(default=False, index=True)
    source: Mapped[str] = mapped_column(String(32), default="project", index=True)


class OrderItem(Base):
    """订单明细（一个订单多个 SKU）。"""

    __tablename__ = "order_items"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    order_id: Mapped[str] = mapped_column(String(36), index=True)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    sku: Mapped[str] = mapped_column(String(64), index=True)
    quantity: Mapped[int] = mapped_column(default=1)
    weight: Mapped[float] = mapped_column(default=0.0)
    package_type: Mapped[str] = mapped_column(String(32), default="tote")
    source_location: Mapped[str] = mapped_column(String(64), default="storage")
    destination: Mapped[str] = mapped_column(String(64), default="outbound")
    reserved_quantity: Mapped[int] = mapped_column(default=0)


class BusinessEvent(Base):
    """统一业务事件账本（P1-21/D1）：订单→任务→货物→AGV→工位→库位→库存流水。

    任一业务状态变化都由同一事件驱动，payload 存上下文；
    页面/报告/进化统一从此表追溯，不做状态推导与视觉补偿。
    幂等（P0-9）：(simulation_id, event_type, entity_id) 唯一——重试/恢复不重复入账。
    """

    __tablename__ = "business_events"
    __table_args__ = (
        UniqueConstraint(
            "simulation_id", "event_type", "entity_id", name="uq_business_event_idempotent"
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    simulation_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(48), index=True)
    entity_type: Mapped[str] = mapped_column(String(32), index=True)  # order/task/cargo/agv/station/stock
    entity_id: Mapped[str] = mapped_column(String(64), index=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    # 幂等/链路字段（P0-9）：sequence 每 run 单调递增；causation/correlation 支持追溯
    sequence: Mapped[int] = mapped_column(default=0, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(96), default="")
    causation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    correlation_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    schema_version: Mapped[int] = mapped_column(default=1)
    # 分层治理（方案八十八~八十九）：AUDIT_EVENT（不可删）/ DOMAIN_EVENT（业务）/ HIGH_FREQUENCY_TELEMETRY（可降采样）
    event_layer: Mapped[str] = mapped_column(String(24), default="DOMAIN_EVENT", index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)


class MetricProjection(Base):
    """指标投影（P0-8）：从 business_events 增量聚合，作为报告/历史的最终业务事实。

    Dashboard 实时 tick 仍读 runtime metrics（实时缓存），
    报告/历史/重放统一读取本投影；events_consumed 为消费 checkpoint。
    """

    __tablename__ = "metric_projections"
    simulation_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    orders_completed: Mapped[int] = mapped_column(default=0)
    orders_total: Mapped[int] = mapped_column(default=0)
    stock_moved_count: Mapped[int] = mapped_column(default=0)
    tasks_completed: Mapped[int] = mapped_column(default=0)
    events_consumed: Mapped[int] = mapped_column(default=0)
    source: Mapped[str] = mapped_column(String(24), default="business_events")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


ALERT_STATUSES = ("OPEN", "ACKNOWLEDGED", "RESOLVED", "IGNORED")


class Alert(Base):
    """项目级告警实体（由仿真事件驱动，页面不得 Mock）。"""

    __tablename__ = "alerts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    run_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    alert_type: Mapped[str] = mapped_column(String(48), index=True)
    level: Mapped[str] = mapped_column(String(16), default="warning", index=True)
    status: Mapped[str] = mapped_column(String(16), default="OPEN", index=True)
    source_type: Mapped[str] = mapped_column(String(32), default="simulation")
    source_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    message: Mapped[str] = mapped_column(Text, default="")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


# =============================================================================
# Phase A: DomainTransitionGuard - 统一状态转移守卫
# =============================================================================

class DomainTransitionRule(Base):
    """状态转移规则定义。

    集中管理所有实体的状态转换规则，包括：
    - Order (订单)
    - SimulationRun (仿真运行)
    - Evolution (进化实验)
    - PlanActivation (计划激活)
    """

    __tablename__ = "domain_transition_rules"
    __table_args__ = (
        UniqueConstraint(
            "entity_type", "from_status", "to_status", name="uq_transition_rule"
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    # 实体类型：order, simulation_run, evolution, plan_activation, task_plan
    entity_type: Mapped[str] = mapped_column(String(32), index=True)
    from_status: Mapped[str] = mapped_column(String(48), index=True)
    to_status: Mapped[str] = mapped_column(String(48), index=True)
    # 允许条件（JSON 表达式或固定值）
    allowed_conditions: Mapped[dict] = mapped_column(JSON, default=dict)
    # 禁止条件
    forbidden_conditions: Mapped[dict] = mapped_column(JSON, default=dict)
    # 转换类型：explicit(用户操作), implicit(系统自动), automatic(定时任务)
    transition_type: Mapped[str] = mapped_column(String(24), default="explicit")
    # 优先级（数字越小优先级越高）
    priority: Mapped[int] = mapped_column(default=100)
    description: Mapped[str] = mapped_column(String(255), default="")
    is_active: Mapped[bool] = mapped_column(default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


class TransitionAuditLog(Base):
    """状态转移审计日志。

    记录所有状态转移的决策，用于追溯和安全审计。
    """

    __tablename__ = "transition_audit_logs"
    __table_args__ = (
        UniqueConstraint(
            "entity_type", "entity_id", "sequence", name="uq_transition_audit_sequence"
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    # 序列号（用于保证顺序）
    sequence: Mapped[int] = mapped_column(default=0, index=True)
    # 实体信息
    entity_type: Mapped[str] = mapped_column(String(32), index=True)
    entity_id: Mapped[str] = mapped_column(String(64), index=True)
    # 状态信息
    from_status: Mapped[str | None] = mapped_column(String(48), nullable=True)
    to_status: Mapped[str] = mapped_column(String(48), index=True)
    # 触发者：user_id, system, scheduler
    triggered_by: Mapped[str] = mapped_column(String(32), default="system", index=True)
    # 守卫决策：ALLOWED, BLOCKED, CONDITIONAL
    guard_decision: Mapped[str] = mapped_column(String(24), index=True)
    # 决策原因
    reason: Mapped[str] = mapped_column(Text, default="")
    # 关联上下文
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    run_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    # 条件评估结果
    conditions_evaluated: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)


# =============================================================================
# Phase B: RequirementVersion - 需求版本化管理
# =============================================================================

class RequirementVersion(Base):
    """需求版本：记录每次需求分析的快照及上游溯源。

    与 GenerationJob 不同，RequirementVersion 是正式的需求版本化记录，
    用于追踪需求变更历史和血缘关系。
    """

    __tablename__ = "requirement_versions"
    __table_args__ = (
        UniqueConstraint("project_id", "version", name="uq_requirement_version"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    version: Mapped[int] = mapped_column(default=1, index=True)

    # 关联的分析任务
    generation_job_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)

    # 需求文本快照
    requirement_text: Mapped[str] = mapped_column(Text)

    # 分析结果快照
    profile: Mapped[dict] = mapped_column(JSON, default=dict)
    assumptions: Mapped[list] = mapped_column(JSON, default=list)
    questions: Mapped[list] = mapped_column(JSON, default=list)
    risks: Mapped[list] = mapped_column(JSON, default=list)
    confidence: Mapped[int] = mapped_column(default=0)
    analysis_method: Mapped[str] = mapped_column(String(48), default="deterministic_fallback")
    candidate_guidance: Mapped[list] = mapped_column(JSON, default=list)

    # 来源文件
    sources: Mapped[list] = mapped_column(JSON, default=list)

    # 版本血缘
    parent_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    change_summary: Mapped[str] = mapped_column(String(255), default="")

    # 状态
    status: Mapped[str] = mapped_column(String(24), default="ACTIVE")  # DRAFT/NEEDS_CONFIRMATION/CONFLICT/ACTIVE/APPROVED/REJECTED/SUPERSEDED/ARCHIVED

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class RequirementSourceRef(Base):
    """需求来源引用：关联 RequirementVersion 与 ProjectFile。"""

    __tablename__ = "requirement_source_refs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    requirement_version_id: Mapped[str] = mapped_column(String(36), index=True)
    file_id: Mapped[str] = mapped_column(String(36), index=True)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class RequirementConflict(Base):
    """需求冲突记录。

    记录分析过程中发现的字段冲突，供用户确认和解决。
    """
    __tablename__ = "requirement_conflicts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    requirement_version_id: Mapped[str] = mapped_column(String(36), index=True)
    project_id: Mapped[str] = mapped_column(String(36), index=True)

    # 冲突类型
    conflict_type: Mapped[str] = mapped_column(String(48), index=True)  # capacity/equipment/conflict
    field_a: Mapped[str] = mapped_column(String(64))
    field_b: Mapped[str] = mapped_column(String(64))
    value_a: Mapped[str] = mapped_column(Text)
    value_b: Mapped[str] = mapped_column(Text)

    # 冲突描述
    description: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(16), default="warning")  # warning/error

    # 解决状态
    resolved: Mapped[bool] = mapped_column(default=False, index=True)
    resolution: Mapped[str | None] = mapped_column(String(24), nullable=True)  # ACCEPT_A/ACCEPT_B/MANUAL
    resolved_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_by: Mapped[str | None] = mapped_column(String(36), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class WarehouseBlueprintVersion(Base):
    """仓库方案蓝图版本（Phase C1，方案十九~二十五）。

    Blueprint 是 AI 需求与编辑器场景之间的语义中间层：AI 只输出结构化
    Blueprint（不生成 Three 代码），几何/布局/设备由 Validator 校验、
    SceneCompiler 确定性编译为 SceneModel。
    状态：DRAFT → VALIDATING → VALID/INVALID → APPROVED → SUPERSEDED
    """

    __tablename__ = "warehouse_blueprint_versions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    requirement_version_id: Mapped[str] = mapped_column(String(36), index=True)
    version: Mapped[int] = mapped_column(default=1, index=True)
    status: Mapped[str] = mapped_column(String(24), default="DRAFT", index=True)
    schema_version: Mapped[str] = mapped_column(String(16), default="1.0")
    blueprint: Mapped[dict] = mapped_column(JSON, default=dict)
    blueprint_hash: Mapped[str] = mapped_column(String(32), default="", index=True)
    validation: Mapped[dict] = mapped_column(JSON, default=dict)
    parent_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    source: Mapped[str] = mapped_column(String(24), default="ai")  # ai / rule / template / user
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class SceneModelCache(Base):
    """SceneCompiler 编译缓存（Phase C5，方案三十二）：Approved Blueprint → SceneModel。

    同 blueprint_hash 重复编译结果一致（确定性验收，方案一百一十一）。
    """

    __tablename__ = "scene_model_cache"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    blueprint_version_id: Mapped[str] = mapped_column(String(36), index=True)
    blueprint_hash: Mapped[str] = mapped_column(String(32), index=True)
    scene_model: Mapped[dict] = mapped_column(JSON, default=dict)
    scene_hash: Mapped[str] = mapped_column(String(32), default="", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
