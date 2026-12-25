"""Project, project-file and project-member endpoints (formerly in main.py)."""

from __future__ import annotations

import hashlib
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database import get_db
from app.domain import (
    get_current_user,
    get_or_404,
    project_file_to_read,
    require_project_access,
    scenario_to_read,
    validate_project_file_content,
)
from app.models import (
    Project,
    ProjectFile,
    ProjectMembership,
    ProjectRequestKey,
    Scenario,
    SimulationRun,
    User,
)
from app.schemas import (
    ProjectCreate,
    ProjectFileRead,
    ProjectMemberRead,
    ProjectMemberUpsert,
    ProjectRead,
    ProjectUpdate,
    ProjectWorkspaceRead,
    ScenarioCreate,
    ScenarioRead,
    SimulationRead,
)
from app.shared import PREFIX, _utcnow

router = APIRouter()


@router.post(f"{PREFIX}/projects", response_model=ProjectRead, status_code=201, tags=["projects"])
def create_project(
    payload: ProjectCreate,
    user: User = Depends(get_current_user),
    request: Request = None,
    db: Session = Depends(get_db),
) -> Project:
    if user.role == "viewer":
        raise HTTPException(status_code=403, detail="只读用户不能创建项目")
    if request:
        key = request.headers.get("X-Idempotency-Key")
        if key:
            existing = (
                db.query(ProjectRequestKey)
                .filter(
                    ProjectRequestKey.request_key == key.strip(),
                    ProjectRequestKey.user_id == user.id,
                )
                .first()
            )
            if existing:
                return db.get(Project, existing.project_id)
    project = Project(name=payload.name.strip(), requirement=payload.requirement.strip())
    db.add(project)
    db.flush()
    db.add(ProjectMembership(project_id=project.id, user_id=user.id, role="owner"))
    if request:
        key = request.headers.get("X-Idempotency-Key")
        if key:
            db.add(
                ProjectRequestKey(request_key=key.strip(), user_id=user.id, project_id=project.id)
            )
    db.commit()
    db.refresh(project)
    return project


@router.get(f"{PREFIX}/projects", response_model=list[ProjectRead], tags=["projects"])
def list_projects(
    include_archived: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Project]:
    query = db.query(Project)
    if user.role != "admin":
        query = query.join(ProjectMembership, ProjectMembership.project_id == Project.id).filter(
            ProjectMembership.user_id == user.id
        )
    if not include_archived:
        query = query.filter(Project.status != "archived")
    return list(query.order_by(Project.created_at.desc()).all())


@router.get(f"{PREFIX}/projects/{{project_id}}", response_model=ProjectRead, tags=["projects"])
def get_project(
    project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> Project:
    return require_project_access(project_id, user, db)


@router.patch(f"{PREFIX}/projects/{{project_id}}", response_model=ProjectRead, tags=["projects"])
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Project:
    project = require_project_access(project_id, user, db, write=True)
    if payload.name is not None:
        existing = (
            db.query(Project)
            .join(ProjectMembership, ProjectMembership.project_id == Project.id)
            .filter(
                ProjectMembership.user_id == user.id,
                Project.name == payload.name.strip(),
                Project.id != project_id,
            )
            .first()
        )
        if existing:
            raise HTTPException(status_code=409, detail=f"项目名称「{payload.name}」已被占用")
        payload.name = payload.name.strip()
    for field_name, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            if field_name == "status" and value == "archived":
                project.archived_at = (
                    __import__("datetime")
                    .datetime.now(__import__("datetime").timezone.utc)
                    .replace(tzinfo=None)
                )
            setattr(project, field_name, value)
    project.updated_at = _utcnow()
    db.commit()
    db.refresh(project)
    return project


@router.get(
    f"{PREFIX}/projects/{{project_id}}/workspace",
    response_model=ProjectWorkspaceRead,
    tags=["projects"],
)
def get_project_workspace(
    project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ProjectWorkspaceRead:
    project = require_project_access(project_id, user, db)
    scenarios = (
        db.query(Scenario)
        .filter(Scenario.project_id == project_id)
        .order_by(Scenario.updated_at.desc())
        .all()
    )
    files = (
        db.query(ProjectFile)
        .filter(ProjectFile.project_id == project_id, ProjectFile.deleted_at.is_(None))
        .order_by(ProjectFile.created_at.desc())
        .all()
    )
    return ProjectWorkspaceRead(
        project=ProjectRead.model_validate(project),
        scenarios=[scenario_to_read(item, db) for item in scenarios],
        files=[project_file_to_read(item) for item in files],
    )


@router.get(
    f"{PREFIX}/projects/{{project_id}}/scenes",
    response_model=list[ScenarioRead],
    tags=["projects"],
)
def list_project_scenes(
    project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[ScenarioRead]:
    """列出项目下的全部场景（Scene 必须包含 project_id）。"""
    require_project_access(project_id, user, db)
    scenes = (
        db.query(Scenario)
        .filter(Scenario.project_id == project_id)
        .order_by(Scenario.updated_at.desc())
        .all()
    )
    return [scenario_to_read(item, db) for item in scenes]


@router.get(
    f"{PREFIX}/projects/{{project_id}}/scenes/active",
    response_model=ScenarioRead | None,
    tags=["projects"],
)
def get_project_active_scene(
    project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ScenarioRead | None:
    """获取当前激活场景。优先级：project.active_scene_id → 最新可用场景。不存在返回 null，不返回 500。"""
    project = require_project_access(project_id, user, db)
    scene: Scenario | None = None
    if project.active_scene_id:
        scene = (
            db.query(Scenario)
            .filter(Scenario.id == project.active_scene_id, Scenario.project_id == project_id)
            .first()
        )
    if scene is None:
        scene = (
            db.query(Scenario)
            .filter(Scenario.project_id == project_id)
            .order_by(Scenario.updated_at.desc())
            .first()
        )
    if scene is None:
        return None
    return scenario_to_read(scene, db)


@router.post(
    f"{PREFIX}/projects/{{project_id}}/scenes",
    response_model=ScenarioRead,
    status_code=201,
    tags=["projects"],
)
def create_project_scene(
    project_id: str,
    payload: ScenarioCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScenarioRead:
    """为项目创建场景，并设为当前激活场景。"""
    require_project_access(project_id, user, db, write=True)
    scene = Scenario(
        id=str(uuid4()),
        project_id=project_id,
        name=payload.name,
        data=payload.data.model_dump() if payload.data else {},
    )
    db.add(scene)
    # Session.get() 取代 SQLAlchemy 2.0 起废弃的 Query.get()
    project = db.get(Project, project_id)
    if project:
        project.active_scene_id = scene.id
    db.commit()
    db.refresh(scene)
    return scenario_to_read(scene, db)


@router.put(
    f"{PREFIX}/projects/{{project_id}}/active-scene",
    response_model=ProjectRead,
    tags=["projects"],
)
def set_project_active_scene(
    project_id: str,
    payload: dict,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Project:
    """设置项目当前激活场景（body: {"scene_id": "..."}）。"""
    scene_id = payload.get("scene_id") if isinstance(payload, dict) else None
    if not scene_id:
        raise HTTPException(status_code=422, detail="缺少 scene_id")
    project = require_project_access(project_id, user, db, write=True)
    scene = (
        db.query(Scenario)
        .filter(Scenario.id == scene_id, Scenario.project_id == project_id)
        .first()
    )
    if not scene:
        raise HTTPException(status_code=404, detail="场景不存在或不属于该项目")
    project.active_scene_id = scene.id
    project.updated_at = _utcnow()
    db.commit()
    db.refresh(project)
    return project


@router.get(
    f"{PREFIX}/projects/{{project_id}}/simulations",
    response_model=list[SimulationRead],
    tags=["projects"],
)
def list_project_simulations(
    project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[SimulationRun]:
    require_project_access(project_id, user, db)
    return list(
        db.query(SimulationRun)
        .filter(SimulationRun.project_id == project_id)
        .order_by(SimulationRun.created_at.desc())
        .all()
    )


@router.get(
    f"{PREFIX}/projects/{{project_id}}/files",
    response_model=list[ProjectFileRead],
    tags=["projects"],
)
def list_project_files(
    project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[ProjectFileRead]:
    require_project_access(project_id, user, db)
    items = (
        db.query(ProjectFile)
        .filter(ProjectFile.project_id == project_id, ProjectFile.deleted_at.is_(None))
        .order_by(ProjectFile.created_at.desc())
        .all()
    )
    return [project_file_to_read(item) for item in items]


@router.post(
    f"{PREFIX}/projects/{{project_id}}/files",
    response_model=ProjectFileRead,
    status_code=201,
    tags=["projects"],
)
async def upload_project_file(
    project_id: str,
    request: Request,
    kind: str = "attachment",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectFileRead:
    require_project_access(project_id, user, db, write=True)
    filename = request.headers.get("X-Filename", f"file-{uuid4().hex[:8]}")
    content_type = request.headers.get("Content-Type", "application/octet-stream")
    ext = Path(filename).suffix.lower()
    ext_map = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".pdf": "application/pdf",
        ".csv": "text/csv",
        ".json": "application/json",
        ".yaml": "application/json",
        ".yml": "application/json",
        ".txt": "text/plain",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xls": "application/vnd.ms-excel",
        ".dwg": "application/acad",
        ".dxf": "image/vnd.dxf",
    }
    # 扩展名白名单（与后端实际解析能力对齐，P0-2）：声明可解析的类型才允许上传
    supported_exts = {
        ".jpg",
        ".jpeg",
        ".png",
        ".pdf",
        ".csv",
        ".json",
        ".yaml",
        ".yml",
        ".txt",
        ".xlsx",
        ".xls",
        ".dwg",
        ".dxf",
    }
    if ext not in supported_exts:
        raise HTTPException(
            status_code=415,
            detail=f"不支持的文件类型 {ext or '(无扩展名)'}（支持：jpg/png/pdf/csv/json/yaml/txt/xlsx/xls/dwg/dxf）",
        )
    # 双扩展名拒绝（P1-10）：evil.csv.exe / report.pdf.bak 等脚本伪装直接拒绝
    if len(Path(filename).suffixes) >= 2:
        raise HTTPException(status_code=415, detail="不支持多扩展名文件（疑似脚本伪装）")
    # MIME 声明校验（P1-10）：声明类型与期望类型冲突（且非通用 octet-stream）→ 415
    expected_mime = ext_map.get(ext, "application/octet-stream")
    declared = content_type.split(";")[0].strip().lower()
    if declared not in {"", "application/octet-stream"} and declared != expected_mime:
        raise HTTPException(
            status_code=415,
            detail=f"文件类型声明与扩展名不符（声明 {declared}，期望 {expected_mime}）",
        )
    # 流式读取（P1-11）：分块累计，边读边算 SHA256，超限立即中断（不整体进内存）
    chunks: list[bytes] = []
    file_sha256 = hashlib.sha256()
    total = 0
    async for chunk in request.stream():
        if not chunk:
            continue
        total += len(chunk)
        if total > settings.max_upload_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"文件超过大小限制（{settings.max_upload_bytes // (1024 * 1024)}MB）",
            )
        chunks.append(chunk)
        file_sha256.update(chunk)
    body = b"".join(chunks)
    if total == 0:
        raise HTTPException(status_code=422, detail="文件为空")
    validate_project_file_content(ext, body)
    upload_dir = Path(settings.upload_dir).resolve()
    upload_dir.mkdir(parents=True, exist_ok=True)
    project_dir = upload_dir / project_id
    project_dir.mkdir(exist_ok=True)
    stored_name = f"{uuid4().hex}{ext}"
    (project_dir / stored_name).write_bytes(body)
    item = ProjectFile(
        project_id=project_id,
        uploader_id=user.id,
        filename=filename,
        stored_name=stored_name,
        content_type=ext_map.get(ext, content_type),
        size=total,
        kind=kind,
        sha256=file_sha256.hexdigest(),
        parse_status="parsed"
        if ext in {".csv", ".json", ".yaml", ".yml", ".txt"}
        else "unsupported",
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return project_file_to_read(item)


@router.get(f"{PREFIX}/projects/{{project_id}}/files/{{file_id}}/download", tags=["projects"])
def download_project_file(
    project_id: str,
    file_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    require_project_access(project_id, user, db)
    item = get_or_404(ProjectFile, file_id, db, "Project file")
    if item.project_id != project_id or item.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Project file not found")
    path = Path(settings.upload_dir).resolve() / project_id / item.stored_name
    if not path.exists():
        raise HTTPException(status_code=404, detail="文件内容不存在")
    return Response(
        content=path.read_bytes(),
        media_type=item.content_type,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(item.filename)}"},
    )


@router.delete(
    f"{PREFIX}/projects/{{project_id}}/files/{{file_id}}", status_code=204, tags=["projects"]
)
def delete_project_file(
    project_id: str,
    file_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    require_project_access(project_id, user, db, write=True)
    item = get_or_404(ProjectFile, file_id, db, "Project file")
    if item.project_id != project_id or item.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Project file not found")
    # 软删除（P1-13）：保留 DB 记录与物理文件，历史分析溯源不被破坏；
    # 物理文件由清理任务在无历史引用且超保留期后回收。
    if item.deleted_at is None:
        item.deleted_at = _utcnow()
        db.commit()
    return Response(status_code=204)


@router.get(
    f"{PREFIX}/projects/{{project_id}}/members",
    response_model=list[ProjectMemberRead],
    tags=["projects"],
)
def list_project_members(
    project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[ProjectMemberRead]:
    require_project_access(project_id, user, db)
    memberships = (
        db.query(ProjectMembership).filter(ProjectMembership.project_id == project_id).all()
    )
    result: list[ProjectMemberRead] = []
    for m in memberships:
        member = db.get(User, m.user_id)
        if member:
            result.append(
                ProjectMemberRead(
                    user_id=member.id,
                    login_name=member.login_name,
                    name=member.name,
                    email=member.email,
                    role=m.role,
                )
            )
    return result


@router.post(
    f"{PREFIX}/projects/{{project_id}}/members", response_model=ProjectMemberRead, tags=["projects"]
)
def add_project_member(
    project_id: str,
    payload: ProjectMemberUpsert,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectMemberRead:
    require_project_access(project_id, user, db, write=True)
    identity = payload.identity.strip().lower()
    member = db.query(User).filter((User.login_name == identity) | (User.email == identity)).first()
    if member is None:
        raise HTTPException(status_code=404, detail="用户不存在，请先注册")
    if member.id == user.id:
        raise HTTPException(status_code=400, detail="不能修改自己的项目权限")
    existing = (
        db.query(ProjectMembership)
        .filter(ProjectMembership.project_id == project_id, ProjectMembership.user_id == member.id)
        .first()
    )
    if existing:
        if existing.role == "owner":
            raise HTTPException(status_code=400, detail="不能修改项目所有者的权限")
        existing.role = payload.role
        db.commit()
        db.refresh(existing)
        return ProjectMemberRead(
            user_id=member.id,
            login_name=member.login_name,
            name=member.name,
            email=member.email,
            role=existing.role,
        )
    membership = ProjectMembership(project_id=project_id, user_id=member.id, role=payload.role)
    db.add(membership)
    db.commit()
    db.refresh(membership)
    return ProjectMemberRead(
        user_id=member.id,
        login_name=member.login_name,
        name=member.name,
        email=member.email,
        role=membership.role,
    )


@router.delete(
    f"{PREFIX}/projects/{{project_id}}/members/{{user_id}}", status_code=204, tags=["projects"]
)
def remove_project_member(
    project_id: str,
    user_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    require_project_access(project_id, user, db, write=True)
    membership = (
        db.query(ProjectMembership)
        .filter(ProjectMembership.project_id == project_id, ProjectMembership.user_id == user_id)
        .first()
    )
    if membership:
        if membership.role == "owner":
            raise HTTPException(status_code=400, detail="不能移除项目所有者")
        if membership.user_id == user.id:
            raise HTTPException(status_code=400, detail="不能移除自己")
        db.delete(membership)
        db.commit()
    return Response(status_code=204)
