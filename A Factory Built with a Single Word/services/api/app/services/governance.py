"""governance.py — 数据治理（Phase F2，方案八十八~九十三）

- cleanup_events：按事件分层 retention（AUDIT 永久 / DOMAIN 180 天 / TELEMETRY 30 天）
- cleanup_logs：日志保留天数（结构化 JSON 日志目录）
- gc_soft_deleted_files：软删文件回收（默认不物理删除，保留 Audit）
- run_cleanup：一次执行全部清理，返回统计
"""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.models import BusinessEvent

# 分层保留期（方案八十八）：审计不可删；业务 180 天；遥测 30 天
EVENT_RETENTION_DAYS = {
    "AUDIT_EVENT": None,  # 永久保留
    "DOMAIN_EVENT": 180,
    "HIGH_FREQUENCY_TELEMETRY": 30,
}


def cleanup_events(db: Session, *, dry_run: bool = False) -> dict[str, int]:
    """按分层保留期清理事件；AUDIT_EVENT 永不删除。返回 {layer: deleted_count}。"""
    stats: dict[str, int] = {}
    now = datetime.now(UTC)
    for layer, days in EVENT_RETENTION_DAYS.items():
        if days is None:
            continue
        cutoff = now - timedelta(days=days)
        query = db.query(BusinessEvent).filter(
            BusinessEvent.event_layer == layer,
            BusinessEvent.occurred_at < cutoff,
        )
        count = query.count()
        if count and not dry_run:
            query.delete(synchronize_session=False)
        stats[layer] = count
    if not dry_run:
        db.commit()
    return stats


def cleanup_logs(log_dir: str | None = None, keep_days: int = 14, *, dry_run: bool = False) -> int:
    """清理超过保留天数的日志文件（结构化 JSON 日志目录）。"""
    if not log_dir or not os.path.isdir(log_dir):
        return 0
    cutoff = datetime.now(UTC) - timedelta(days=keep_days)
    deleted = 0
    for name in os.listdir(log_dir):
        path = os.path.join(log_dir, name)
        try:
            if not os.path.isfile(path):
                continue
            mtime = datetime.fromtimestamp(os.path.getmtime(path), UTC)
            if mtime < cutoff:
                if not dry_run:
                    os.unlink(path)
                deleted += 1
        except OSError:
            continue
    return deleted


def gc_soft_deleted_files(db: Session, *, physically_delete: bool = False, dry_run: bool = False) -> int:
    """软删除文件治理（方案九十三）：默认不物理删除；仅统计待回收数量。

    physically_delete=True 时回收超过保留期（默认 30 天）的软删文件。
    """
    from app.models import ProjectFile

    cutoff = datetime.now(UTC) - timedelta(days=30)
    items = (
        db.query(ProjectFile)
        .filter(ProjectFile.deleted_at.isnot(None), ProjectFile.deleted_at < cutoff)
        .all()
    )
    if not items or dry_run or not physically_delete:
        return len(items)
    from app.core.config import settings
    from pathlib import Path

    removed = 0
    for item in items:
        try:
            disk_path = Path(settings.upload_dir).resolve() / item.project_id / item.stored_name
            if disk_path.exists():
                disk_path.unlink()
            removed += 1
        except OSError:
            continue
    db.commit()
    return removed


def run_cleanup(db: Session, *, physically_delete_files: bool = False, dry_run: bool = False) -> dict[str, Any]:
    """执行全部清理（可定时任务调用）。"""
    return {
        "events": cleanup_events(db, dry_run=dry_run),
        "logs_deleted": cleanup_logs(dry_run=dry_run),
        "soft_deleted_files": gc_soft_deleted_files(db, physically_delete=physically_delete_files, dry_run=dry_run),
    }
