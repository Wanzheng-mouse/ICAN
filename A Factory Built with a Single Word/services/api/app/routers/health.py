"""Health-check endpoints (formerly in main.py)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.shared import PREFIX

router = APIRouter()


@router.get(f"{PREFIX}/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health")
@router.get("/api/health")
def health_alt() -> dict[str, str]:
    return {"status": "ok"}


@router.get(f"{PREFIX}/system/health", tags=["system"])
def system_health(db: Session = Depends(get_db)) -> dict:
    """SystemHealthChecker（方案七十九~八十/一百三十三）：14 项 PASS/WARN/FAIL。"""
    from app.services.health_checker import check_system_health

    return check_system_health(db)


@router.post(f"{PREFIX}/system/cleanup", tags=["system"])
def run_cleanup(db: Session = Depends(get_db), dry_run: bool = True) -> dict:
    """数据治理（方案八十八~九十三）：事件 retention/日志/软删文件。默认 dry-run。"""
    from app.services.governance import run_cleanup

    return run_cleanup(db, dry_run=dry_run)
