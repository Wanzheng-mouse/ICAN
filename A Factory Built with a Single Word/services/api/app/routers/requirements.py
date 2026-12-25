"""Requirement endpoints (Phase B1).

需求版本化管理 API：
- 列表、详情、激活、版本血缘
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db, new_id
from app.domain import get_current_user, require_project_access
from app.models import GenerationJob, RequirementConflict, RequirementVersion, User
from app.schemas import (
    RequirementAnalysisRead,
    RequirementConflictRead,
    RequirementLineageRead,
    RequirementVersionCreate,
    RequirementVersionRead,
)
from app.shared import PREFIX

router = APIRouter()


@router.get(
    f"{PREFIX}/projects/{{project_id}}/requirements",
    response_model=list[RequirementVersionRead],
    tags=["requirements"],
)
def list_requirements(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RequirementVersion]:
    """列出项目的所有需求版本。"""
    require_project_access(project_id, user, db)

    versions = (
        db.query(RequirementVersion)
        .filter(RequirementVersion.project_id == project_id)
        .order_by(RequirementVersion.version.desc())
        .all()
    )
    return versions


@router.get(
    f"{PREFIX}/projects/{{project_id}}/requirements/{{version_id}}",
    response_model=RequirementVersionRead,
    tags=["requirements"],
)
def get_requirement(
    project_id: str,
    version_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RequirementVersion:
    """获取指定需求版本详情。"""
    require_project_access(project_id, user, db)

    version = db.get(RequirementVersion, version_id)
    if not version or version.project_id != project_id:
        raise HTTPException(status_code=404, detail="需求版本不存在")
    return version


@router.post(
    f"{PREFIX}/projects/{{project_id}}/requirements",
    response_model=RequirementVersionRead,
    status_code=201,
    tags=["requirements"],
)
def create_requirement(
    project_id: str,
    payload: RequirementVersionCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RequirementVersion:
    """创建新的需求版本。

    基于提供的需求文本创建正式的需求版本记录。
    """
    require_project_access(project_id, user, db, write=True)

    # 获取下一个版本号
    latest = (
        db.query(RequirementVersion)
        .filter(RequirementVersion.project_id == project_id)
        .order_by(RequirementVersion.version.desc())
        .first()
    )
    next_version = (latest.version + 1) if latest else 1

    version = RequirementVersion(
        id=new_id(),
        project_id=project_id,
        version=next_version,
        requirement_text=payload.requirement_text,
        sources=[s.model_dump() for s in payload.sources],
        parent_version_id=payload.parent_version_id,
        change_summary=payload.change_summary,
        analysis_method="deterministic_fallback",
    )
    db.add(version)
    db.commit()
    db.refresh(version)
    return version


@router.post(
    f"{PREFIX}/projects/{{project_id}}/requirements/{{version_id}}/activate",
    response_model=RequirementVersionRead,
    tags=["requirements"],
)
def activate_requirement(
    project_id: str,
    version_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RequirementVersion:
    """激活指定的需求版本。

    将指定版本设为 ACTIVE，其他版本标记为 SUPERSEDED。
    """
    require_project_access(project_id, user, db, write=True)

    version = db.get(RequirementVersion, version_id)
    if not version or version.project_id != project_id:
        raise HTTPException(status_code=404, detail="需求版本不存在")

    # 将所有版本标记为 SUPERSEDED
    db.query(RequirementVersion).filter(
        RequirementVersion.project_id == project_id,
        RequirementVersion.status == "ACTIVE",
    ).update({"status": "SUPERSEDED"})

    # 激活指定版本
    version.status = "ACTIVE"
    db.commit()
    db.refresh(version)
    return version


@router.get(
    f"{PREFIX}/projects/{{project_id}}/requirements/{{version_id}}/lineage",
    response_model=RequirementLineageRead,
    tags=["requirements"],
)
def get_requirement_lineage(
    project_id: str,
    version_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RequirementLineageRead:
    """获取需求血缘链（父→子→孙）。"""
    require_project_access(project_id, user, db)

    version = db.get(RequirementVersion, version_id)
    if not version or version.project_id != project_id:
        raise HTTPException(status_code=404, detail="需求版本不存在")

    # 向上追溯父链
    lineage = []
    current = version
    visited = set()
    while current and current.id not in visited:
        lineage.append(current)
        visited.add(current.id)
        if current.parent_version_id:
            current = db.get(RequirementVersion, current.parent_version_id)
        else:
            current = None

    # 反转使父在前
    lineage.reverse()
    return RequirementLineageRead(versions=lineage)


@router.get(
    f"{PREFIX}/projects/{{project_id}}/requirements/{{version_id}}/conflicts",
    response_model=list[RequirementConflictRead],
    tags=["requirements"],
)
def get_requirement_conflicts(
    project_id: str,
    version_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RequirementConflict]:
    """获取需求版本的冲突列表。"""
    require_project_access(project_id, user, db)

    version = db.get(RequirementVersion, version_id)
    if not version or version.project_id != project_id:
        raise HTTPException(status_code=404, detail="需求版本不存在")

    conflicts = (
        db.query(RequirementConflict)
        .filter(
            RequirementConflict.requirement_version_id == version_id,
            RequirementConflict.resolved == False,  # noqa: E712
        )
        .all()
    )
    return conflicts


@router.post(
    f"{PREFIX}/projects/{{project_id}}/requirements/{{version_id}}/resolve-conflicts",
    status_code=204,
    tags=["requirements"],
)
def resolve_conflict(
    project_id: str,
    version_id: str,
    conflict_id: str,
    resolution: str,  # ACCEPT_A / ACCEPT_B / MANUAL
    resolved_value: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """解决指定的需求冲突。"""
    require_project_access(project_id, user, db, write=True)

    conflict = db.get(RequirementConflict, conflict_id)
    if not conflict or conflict.requirement_version_id != version_id:
        raise HTTPException(status_code=404, detail="冲突记录不存在")

    from app.shared import _utcnow

    conflict.resolved = True
    conflict.resolution = resolution
    conflict.resolved_value = resolved_value
    conflict.resolved_by = user.id
    conflict.resolved_at = _utcnow()
    db.commit()


# =============================================================================
# 与 GenerationJob 集成
# =============================================================================

@router.post(
    f"{PREFIX}/projects/{{project_id}}/requirements/analyze",
    response_model=RequirementVersionRead,
    status_code=201,
    tags=["requirements"],
)
def analyze_requirement(
    project_id: str,
    payload: RequirementVersionCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RequirementVersion:
    """正式需求分析（Phase B7）：同步执行 规则+LLM 分析 → RequirementVersion。

    流程：结构化分析 → 字段溯源 → 冲突检测 → 缺失字段识别 → 落库 DRAFT。
    冲突绝不静默覆盖（RequirementConflict 表）；缺失字段标记 MISSING_REQUIRED，
    建议值放 suggested_value，用户 confirm 后才进入正式画像。
    """
    require_project_access(project_id, user, db, write=True)

    from app.routers.generation import _build_analysis, _enrich_sources_with_content
    from app.services.requirement_detector import (
        detect_field_conflicts,
        detect_missing_fields,
    )

    sources = [s.model_dump() for s in payload.sources]
    analysis = _build_analysis(payload.requirement_text, sources)
    profile = analysis.get("profile") or {}
    # 冲突检测用含内容预览的来源（file_id 读取 / 直接携带 content）
    enriched_sources = _enrich_sources_with_content(sources)

    latest = (
        db.query(RequirementVersion)
        .filter(RequirementVersion.project_id == project_id)
        .order_by(RequirementVersion.version.desc())
        .first()
    )
    next_version = (latest.version + 1) if latest else 1

    version = RequirementVersion(
        id=new_id(),
        project_id=project_id,
        version=next_version,
        requirement_text=payload.requirement_text,
        profile=profile,
        assumptions=analysis.get("assumptions", []),
        questions=analysis.get("questions", []),
        risks=analysis.get("risks", []),
        confidence=analysis.get("confidence", 0),
        analysis_method=analysis.get("analysis_method", "deterministic_fallback"),
        candidate_guidance=analysis.get("candidate_guidance", []),
        sources=sources,
        parent_version_id=payload.parent_version_id,
        change_summary=payload.change_summary or "AI 需求分析生成",
        status="DRAFT",
    )
    db.add(version)
    db.flush()

    # 冲突检测（方案第九条）：多来源同字段不同值 → CONFLICT（不静默选）
    from app.services.requirement_detector import REQUIRED_FIELDS

    conflicts = detect_field_conflicts(enriched_sources, profile)
    for conflict in conflicts:
        field = conflict["field"]
        label = REQUIRED_FIELDS.get(field, field)
        db.add(
            RequirementConflict(
                requirement_version_id=version.id,
                project_id=project_id,
                conflict_type="conflict",
                field_a=field,
                field_b=field,
                value_a=str(conflict["values"][0]) if conflict["values"] else "",
                value_b=str(conflict["values"][-1]) if len(conflict["values"]) > 1 else "",
                description=(
                    f"{label}({field}) 多来源取值冲突：{conflict['values']}"
                    f"（来源 {conflict['sources']}），需用户裁决"
                ),
                severity="warning",
                resolved=False,
            )
        )
    # 缺失字段（方案第十条）：标记 MISSING_REQUIRED + suggested_value，不填默认
    missing = detect_missing_fields(profile)
    if missing:
        issues = list(version.risks)
        issues.append(
            "缺失关键字段：" + "、".join(f"{m['label']}({m['field']})" for m in missing)
            + "——建议值已给出，请确认后生效"
        )
        version.risks = issues
        version.profile = {**profile, "_missing_required": missing}
    db.commit()
    db.refresh(version)
    return version


@router.post(
    f"{PREFIX}/projects/{{project_id}}/requirements/{{version_id}}/confirm",
    response_model=RequirementVersionRead,
    tags=["requirements"],
)
def confirm_requirement_fields(
    project_id: str,
    version_id: str,
    payload: dict,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RequirementVersion:
    """用户确认字段（方案第一百〇三条）：confirmed_fields 以 USER_CONFIRMED 优先级
    覆盖画像；确认后状态 DRAFT → ACTIVE（正式 Requirement）。"""
    require_project_access(project_id, user, db, write=True)
    version = db.get(RequirementVersion, version_id)
    if not version or version.project_id != project_id:
        raise HTTPException(status_code=404, detail="需求版本不存在")

    from app.services.requirement_detector import apply_user_confirmation

    confirmed = payload.get("confirmed_fields") or {}
    if confirmed:
        version.profile = apply_user_confirmation(version.profile or {}, confirmed)
    # 缺失项确认：suggested_value 转正
    missing = (version.profile or {}).get("_missing_required") or []
    for item in missing:
        field = item.get("field")
        if confirmed.get(field) is None and item.get("confirmed") is False:
            pass
    profile = dict(version.profile or {})
    profile.pop("_missing_required", None)
    for item in missing:
        if confirmed.get(item.get("field")) is not None:
            profile[item["field"]] = confirmed[item["field"]]
    version.profile = profile
    version.status = "ACTIVE"
    version.change_summary = f"{version.change_summary or ''}；用户确认字段 {len(confirmed)} 项"
    db.commit()
    db.refresh(version)
    return version


@router.post(
    f"{PREFIX}/projects/{{project_id}}/requirements/{{version_id}}/approve",
    response_model=RequirementVersionRead,
    tags=["requirements"],
)
def approve_requirement(
    project_id: str,
    version_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RequirementVersion:
    """审批需求版本（方案第一百〇四条）：APPROVED 后才能进入 Blueprint 生成。"""
    require_project_access(project_id, user, db, write=True)
    version = db.get(RequirementVersion, version_id)
    if not version or version.project_id != project_id:
        raise HTTPException(status_code=404, detail="需求版本不存在")
    if version.status == "DRAFT":
        raise HTTPException(status_code=409, detail="需求尚未确认（DRAFT），请先确认字段")
    from app.shared import _utcnow

    version.status = "APPROVED"
    version.approved_at = _utcnow()
    db.commit()
    db.refresh(version)
    return version


@router.post(
    f"{PREFIX}/projects/{{project_id}}/requirements/from-generation/{{job_id}}",
    response_model=RequirementVersionRead,
    status_code=201,
    tags=["requirements"],
)
def create_from_generation(
    project_id: str,
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RequirementVersion:
    """从 GenerationJob 创建正式的需求版本。

    将 AI 分析结果固化为正式的需求版本记录。
    """
    require_project_access(project_id, user, db, write=True)

    job = db.get(GenerationJob, job_id)
    if not job or job.project_id != project_id:
        raise HTTPException(status_code=404, detail="生成任务不存在")

    if job.status not in ("analyzed", "ready"):
        raise HTTPException(
            status_code=400,
            detail=f"生成任务状态为 {job.status}，需要先完成分析",
        )

    # 获取下一个版本号
    latest = (
        db.query(RequirementVersion)
        .filter(RequirementVersion.project_id == project_id)
        .order_by(RequirementVersion.version.desc())
        .first()
    )
    next_version = (latest.version + 1) if latest else 1

    analysis = job.analysis or {}

    version = RequirementVersion(
        id=new_id(),
        project_id=project_id,
        version=next_version,
        generation_job_id=job_id,
        requirement_text=job.requirement,
        profile=analysis.get("profile", {}),
        assumptions=analysis.get("assumptions", []),
        questions=analysis.get("questions", []),
        risks=analysis.get("risks", []),
        confidence=analysis.get("confidence", 0),
        analysis_method=analysis.get("analysis_method", "agnes_structured_output"),
        candidate_guidance=analysis.get("candidate_guidance", []),
        sources=job.source_files,
    )
    db.add(version)
    db.commit()
    db.refresh(version)
    return version
