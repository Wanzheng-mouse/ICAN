"""Scenario endpoints (formerly in main.py)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.domain import (
    add_scenario_version,
    get_current_user,
    latest_scenario_version,
    require_project_access,
    require_scenario_access,
    scenario_to_read,
)
from app.models import Project, Scenario, ScenarioRequestKey, ScenarioVersion, User
from app.schemas import (
    ScenarioAutoLayoutRead,
    ScenarioAutoLayoutRequest,
    ScenarioCreate,
    ScenarioData,
    ScenarioRead,
    ScenarioUpdate,
    ScenarioValidationRead,
    ScenarioValidationRequest,
    ScenarioVersionRead,
)
from app.shared import PREFIX, scenario_service

router = APIRouter()


@router.post(
    f"{PREFIX}/scenarios", response_model=ScenarioRead, status_code=201, tags=["scenarios"]
)
def create_scenario(
    payload: ScenarioCreate,
    user: User = Depends(get_current_user),
    request: Request = None,
    db: Session = Depends(get_db),
) -> ScenarioRead:
    require_project_access(payload.project_id, user, db, write=True)
    request_key: str | None = None
    if request:
        request_key = (request.headers.get("X-Idempotency-Key") or "").strip() or None
        if request_key:
            existing = (
                db.query(ScenarioRequestKey)
                .filter(
                    ScenarioRequestKey.request_key == request_key,
                    ScenarioRequestKey.user_id == user.id,
                )
                .first()
            )
            if existing:
                return scenario_to_read(db.get(Scenario, existing.scenario_id), db)
    scenario = Scenario(
        project_id=payload.project_id,
        name=payload.name,
        data=payload.data.model_dump() if isinstance(payload.data, ScenarioData) else payload.data,
    )
    db.add(scenario)
    db.flush()
    add_scenario_version(db, scenario, 1)
    if request_key:
        db.add(
            ScenarioRequestKey(request_key=request_key, user_id=user.id, scenario_id=scenario.id)
        )
    project = db.get(Project, payload.project_id)
    if project is not None and project.status == "draft":
        project.status = "active"
    db.commit()
    db.refresh(scenario)
    return scenario_to_read(scenario, db)


@router.get(f"{PREFIX}/scenarios/{{scenario_id}}", response_model=ScenarioRead, tags=["scenarios"])
def get_scenario(
    scenario_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ScenarioRead:
    return scenario_to_read(require_scenario_access(scenario_id, user, db), db)


@router.put(f"{PREFIX}/scenarios/{{scenario_id}}", response_model=ScenarioRead, tags=["scenarios"])
def update_scenario(
    scenario_id: str,
    payload: ScenarioUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScenarioRead:
    scenario = require_scenario_access(scenario_id, user, db, write=True)
    current_version = latest_scenario_version(db, scenario_id)
    if payload.expected_version is not None and payload.expected_version != current_version:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "SCENARIO_VERSION_CONFLICT",
                "message": "场景已被其他会话更新，请重新加载后再保存",
                "current_version": current_version,
            },
        )
    validation = scenario_service.validate(payload.data)
    if not validation.valid:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "SCENARIO_VALIDATION_FAILED",
                "message": "场景校验失败",
                "issues": [issue.model_dump() for issue in validation.errors],
            },
        )
    if payload.name is not None:
        scenario.name = payload.name
    scenario.data = payload.data.model_dump()
    # 服务端唯一路网（P0-5）：保存时重建导航图 + 校验，物理尺度元数据（P0-6/P0-7）
    from app.services.navigation_graph import build_navigation_graph, validate_navigation_graph, editor_to_meter

    graph = build_navigation_graph(scenario.data)
    graph_validation = validate_navigation_graph(graph)
    # 物理画像（P0-7）：优先取关联需求分析任务的 profile.physical（长宽高等真实尺寸）
    physical: dict | None = None
    from app.models import GenerationJob

    if scenario.generation_job_id:
        job = db.get(GenerationJob, scenario.generation_job_id)
        if job:
            physical = ((job.analysis or {}).get("profile") or {}).get("physical") or None
    if not physical:
        # 兜底：场景数据内嵌的 physical 字段（编辑器可回填）
        physical = (scenario.data.get("physical") or {}).get("dimensions") or None
    scenario.navigation_graph = {**graph, "validation": graph_validation}
    scenario.physical_units = editor_to_meter(scenario.data, physical)
    db.flush()
    # 场景变化 → 关联计划标记 stale（P1-14）：旧计划不再适用于新布局
    from app.models import SimulationRun, TaskPlan

    affected_runs = (
        db.query(SimulationRun)
        .filter(SimulationRun.scenario_id == scenario.id, SimulationRun.status.in_(["created", "paused", "idle"]))
        .all()
    )
    for run in affected_runs:
        plan = (
            db.query(TaskPlan)
            .filter(TaskPlan.simulation_id == run.id)
            .order_by(TaskPlan.created_at.desc())
            .first()
        )
        if plan and plan.status not in ("COMPLETED", "EXECUTING"):
            plan.status = "STALE"
    # Use savepoint to atomically insert the version row.  If a concurrent
    # request committed version=N+1 between our read and write, the
    # UniqueConstraint on (scenario_id, version) fires and we re-raise
    # with the actual current version so the caller can retry.
    try:
        with db.begin_nested():
            add_scenario_version(db, scenario, current_version + 1)
            db.flush()
    except IntegrityError:
        db.rollback()
        actual_version = latest_scenario_version(db, scenario_id)
        raise HTTPException(
            status_code=409,
            detail={
                "code": "SCENARIO_VERSION_CONFLICT",
                "message": "保存时检测到版本冲突，请重新加载后再保存",
                "current_version": actual_version,
            },
        ) from None
    db.commit()
    db.refresh(scenario)
    return scenario_to_read(scenario, db)


@router.post(
    f"{PREFIX}/scenarios/{{scenario_id}}/validate",
    response_model=ScenarioValidationRead,
    tags=["scenarios"],
)
def validate_scenario(
    scenario_id: str,
    payload: ScenarioValidationRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScenarioValidationRead:
    require_scenario_access(scenario_id, user, db)
    return scenario_service.validate_raw(payload.data)[1]


@router.post(
    f"{PREFIX}/scenarios/{{scenario_id}}/auto-layout",
    response_model=ScenarioAutoLayoutRead,
    tags=["scenarios"],
)
def auto_layout_scenario(
    scenario_id: str,
    payload: ScenarioAutoLayoutRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScenarioAutoLayoutRead:
    require_scenario_access(scenario_id, user, db, write=True)
    return scenario_service.auto_layout(payload.data)


@router.get(
    f"{PREFIX}/scenarios/{{scenario_id}}/versions",
    response_model=list[ScenarioVersionRead],
    tags=["scenarios"],
)
def list_scenario_versions(
    scenario_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[ScenarioVersionRead]:
    require_scenario_access(scenario_id, user, db)
    versions = (
        db.query(ScenarioVersion)
        .filter(ScenarioVersion.scenario_id == scenario_id)
        .order_by(ScenarioVersion.version.asc())
        .all()
    )
    return [
        ScenarioVersionRead(
            id=v.id,
            scenario_id=v.scenario_id,
            version=v.version,
            name=v.name,
            data=v.data,
            created_at=str(v.created_at),
        )
        for v in versions
    ]


@router.get(f"{PREFIX}/scenarios/templates/golden", tags=["scenarios"])
def get_golden_templates() -> dict:
    """List all curated parametric golden warehouse templates."""
    from app.services.golden_templates import list_golden_templates

    return {"templates": list_golden_templates()}


@router.post(
    f"{PREFIX}/projects/{{project_id}}/scenarios/from-template",
    response_model=ScenarioRead,
    status_code=201,
    tags=["scenarios"],
)
def create_scenario_from_golden_template(
    project_id: str,
    template_id: str = "symmetric_dual_end_v1",
    rack_rows: int | None = None,
    rack_cols: int | None = None,
    inbound_arms: int | None = None,
    outbound_arms: int | None = None,
    agv_count: int | None = None,
    charger_count: int | None = None,
    agv_speed_factor: float | None = None,
    inbound_ratio: float | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScenarioRead:
    """Create a scenario in *project_id* from any golden template with optional overrides."""
    from app.services.golden_templates import build_warehouse_from_template

    require_project_access(project_id, user, db, write=True)
    tpl = build_warehouse_from_template(
        template_id,
        rack_rows=rack_rows,
        rack_cols=rack_cols,
        inbound_arms=inbound_arms,
        outbound_arms=outbound_arms,
        agv_count=agv_count,
        charger_count=charger_count,
        agv_speed_factor=agv_speed_factor,
        inbound_ratio=inbound_ratio,
    )
    scenario = Scenario(
        project_id=project_id,
        name=tpl["name"],
        data=tpl["data"],
        navigation_graph=tpl["navigation_graph"],
    )
    db.add(scenario)
    db.flush()
    add_scenario_version(db, scenario, 1)
    project = db.get(Project, project_id)
    if project is not None and project.status == "draft":
        project.status = "active"
    db.commit()
    db.refresh(scenario)
    return scenario_to_read(scenario, db)


@router.get(f"{PREFIX}/scenarios/templates/symmetric", tags=["scenarios"])
def get_symmetric_warehouse_template(
    rack_rows: int = 2,
    rack_cols: int = 6,
    inbound_arms: int = 2,
    outbound_arms: int = 2,
    agv_count: int = 9,
    charger_count: int = 2,
) -> dict:
    """Return a parametric dual-end symmetric golden reference warehouse template."""
    from app.services.golden_templates import build_symmetric_warehouse_template

    return build_symmetric_warehouse_template(
        rack_rows=rack_rows,
        rack_cols=rack_cols,
        inbound_arms=inbound_arms,
        outbound_arms=outbound_arms,
        agv_count=agv_count,
        charger_count=charger_count,
    )


@router.post(
    f"{PREFIX}/projects/{{project_id}}/scenarios/from-symmetric-template",
    response_model=ScenarioRead,
    status_code=201,
    tags=["scenarios"],
)
def create_scenario_from_symmetric_template(
    project_id: str,
    rack_rows: int = 2,
    rack_cols: int = 6,
    inbound_arms: int = 2,
    outbound_arms: int = 2,
    agv_count: int = 9,
    charger_count: int = 2,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScenarioRead:
    """Create a new scenario in *project_id* from the golden symmetric template."""
    from app.services.golden_templates import build_symmetric_warehouse_template

    require_project_access(project_id, user, db, write=True)
    tpl = build_symmetric_warehouse_template(
        rack_rows=rack_rows,
        rack_cols=rack_cols,
        inbound_arms=inbound_arms,
        outbound_arms=outbound_arms,
        agv_count=agv_count,
        charger_count=charger_count,
    )
    scenario = Scenario(
        project_id=project_id,
        name=tpl["name"],
        data=tpl["data"],
        navigation_graph=tpl["navigation_graph"],
    )
    db.add(scenario)
    db.flush()
    add_scenario_version(db, scenario, 1)
    project = db.get(Project, project_id)
    if project is not None and project.status == "draft":
        project.status = "active"
    db.commit()
    db.refresh(scenario)
    return scenario_to_read(scenario, db)
