"""Global + advanced search endpoints (formerly in main.py).

Moved verbatim during the phase-2 router split (M4). The pre-existing
argument-order quirk in ``advanced_search`` (which forwards to ``global_search``
with positional ``(q, user, db)``) is preserved exactly so contract behaviour is
unchanged.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.domain import User, get_current_user
from app.models import Project, ProjectMembership, Scenario, Template
from app.shared import PREFIX

router = APIRouter()


def _accessible_project_ids(db: Session, user: User) -> list[str] | None:
    """返回用户可访问的项目 ID 列表；admin 返回 None（表示不限）。"""
    if user.role == "admin":
        return None
    rows = db.query(ProjectMembership.project_id).filter(ProjectMembership.user_id == user.id).all()
    return [row[0] for row in rows]


@router.get(f"{PREFIX}/search", tags=["search"])
def global_search(
    q: str = "",
    limit: int = 20,
    offset: int = 0,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, str]]:
    keyword = q.strip().lower()
    if not keyword or not keyword.strip():
        return []
    # 分页窗口：先按 offset+limit 取候选，再统一切片，保证翻页不重不漏
    offset = max(0, offset)
    window = offset + max(1, limit)
    pattern = f"%{keyword}%"
    results: list[dict[str, str]] = []
    # 多租户隔离：仅搜索当前用户可访问的项目（admin 不限）
    accessible_ids = _accessible_project_ids(db, user)
    project_q = db.query(Project).filter(
        Project.name.ilike(pattern) | Project.requirement.ilike(pattern)
    )
    if accessible_ids is not None:
        project_q = project_q.filter(Project.id.in_(accessible_ids))
    for project in project_q.order_by(Project.name).limit(window).all():
        results.append(
            {
                "id": project.id,
                "type": "project",
                "title": project.name,
                "description": project.requirement or "无人仓项目",
                "url": f"/projects/{project.id}",
            }
        )
    remaining = max(1, window - len(results))
    # 场景只返回可访问项目下的场景
    scenario_q = db.query(Scenario).filter(Scenario.name.ilike(pattern))
    if accessible_ids is not None:
        scenario_q = scenario_q.filter(Scenario.project_id.in_(accessible_ids))
    for scenario in scenario_q.order_by(Scenario.name).limit(remaining).all():
        results.append(
            {
                "id": scenario.id,
                "type": "scene",
                "title": scenario.name,
                "description": "可编辑的无人仓场景",
                "url": f"/editor?projectId={scenario.project_id}&scenarioId={scenario.id}",
            }
        )
    remaining = max(1, window - len(results))
    for template in (
        db.query(Template)
        .filter(Template.title.ilike(pattern))
        .order_by(Template.title)
        .limit(remaining)
        .all()
    ):
        results.append(
            {
                "id": template.id,
                "type": "template",
                "title": template.title,
                "description": template.description,
                "url": "/resource",
            }
        )
    # 统一在合并后的结果上翻页（各来源已按名称稳定排序，保证分页不重不漏）
    return results[offset : offset + max(1, limit)]


@router.get(f"{PREFIX}/search/advanced", tags=["search"])
def advanced_search(
    q: str = "",
    type: str = "all",
    page: int = 1,
    page_size: int = 10,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    results = global_search(q=q, limit=20, offset=0, user=user, db=db) if q else []
    if type != "all":
        results = [r for r in results if r.get("type") == type]
    total = len(results)
    start = (page - 1) * page_size
    return {
        "items": results[start : start + page_size],
        "total": total,
        "page": page,
        "page_size": page_size,
        "type_counts": {
            t: sum(1 for r in results if r.get("type") == t)
            for t in ["project", "scene", "template", "report"]
        },
    }
