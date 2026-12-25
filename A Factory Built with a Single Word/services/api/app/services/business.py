"""Project business service: orders / alerts / metrics.

Orders are *project entities* (persisted across simulation runs) while the
simulation engine keeps its own runtime orders.  A project order can be
injected into a running simulation via the existing runtime order path;
conversely the engine's completed orders can be projected back into the
project entity table (report history).

Alerts are created from simulation events (never mocked by pages) and have
an explicit state machine: OPEN → ACKNOWLEDGED → RESOLVED / IGNORED.
"""

from __future__ import annotations

import random
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models import Alert, Order, OrderItem
from app.shared import _utcnow

ORDER_STATUSES = ("CREATED", "ALLOCATED", "PICKING", "TRANSPORTING", "WAITING_UNLOAD", "UNLOADING", "PACKING", "READY_TO_SHIP", "SHIPPED", "COMPLETED", "BLOCKED", "FAILED", "CANCELLED")

# 合法订单状态转换（集中管理，禁止前端随意改 status）
ORDER_TRANSITIONS: dict[str, set[str]] = {
    "CREATED": {"ALLOCATED", "CANCELLED"},
    "ALLOCATED": {"PICKING", "BLOCKED", "CANCELLED"},
    "PICKING": {"TRANSPORTING", "BLOCKED", "FAILED", "CANCELLED"},
    "TRANSPORTING": {"WAITING_UNLOAD", "BLOCKED", "FAILED", "CANCELLED"},
    "WAITING_UNLOAD": {"UNLOADING", "BLOCKED", "FAILED"},
    "UNLOADING": {"PACKING", "BLOCKED", "FAILED"},
    "PACKING": {"READY_TO_SHIP", "BLOCKED", "FAILED"},
    "READY_TO_SHIP": {"SHIPPED", "BLOCKED", "FAILED"},
    "SHIPPED": {"COMPLETED", "FAILED"},
    "BLOCKED": {"PICKING", "TRANSPORTING", "WAITING_UNLOAD", "UNLOADING", "PACKING", "READY_TO_SHIP", "FAILED", "CANCELLED"},
    "FAILED": {"CANCELLED"},
    "COMPLETED": set(),
    "CANCELLED": set(),
}

ALERT_STATUSES = ("OPEN", "ACKNOWLEDGED", "RESOLVED", "IGNORED")


def can_transition_order(from_status: str, to_status: str) -> bool:
    return to_status in ORDER_TRANSITIONS.get(from_status, set())


def serialize_order(order: Order, items: list[OrderItem] | None = None) -> dict[str, Any]:
    return {
        "id": order.id,
        "project_id": order.project_id,
        "scene_id": order.scene_id,
        "order_no": order.order_no,
        "type": order.type,
        "priority": order.priority,
        "status": order.status,
        "current_stage": order.current_stage,
        "sku": order.sku,
        "quantity": order.quantity,
        "package_type": order.package_type,
        "weight": order.weight,
        "source_location": order.source_location,
        "destination": order.destination,
        "deadline": order.deadline.isoformat() if order.deadline else None,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "updated_at": order.updated_at.isoformat() if order.updated_at else None,
        "completed_at": order.completed_at.isoformat() if order.completed_at else None,
        "items": [
            {
                "id": item.id,
                "sku": item.sku,
                "quantity": item.quantity,
                "weight": item.weight,
                "package_type": item.package_type,
                "source_location": item.source_location,
                "destination": item.destination,
            }
            for item in (items or [])
        ],
    }


def create_order(
    db: Session,
    project_id: str,
    *,
    order_type: str = "outbound",
    priority: int = 3,
    items: list[dict[str, Any]] | None = None,
    deadline: datetime | None = None,
    source_location: str = "storage",
    destination: str = "outbound",
) -> Order:
    """Create a project order entity. Items default to one generic line."""
    if not items:
        items = [
            {
                "sku": f"SKU-{random.randint(1000, 9999)}",
                "quantity": 1,
                "weight": 2.5,
                "package_type": "tote",
                "source_location": source_location,
                "destination": destination,
            }
        ]
    order_no = f"SO-{datetime.now(UTC).strftime('%Y%m%d')}-{random.randint(10000, 99999)}"
    order = Order(
        project_id=project_id,
        order_no=order_no,
        type=order_type,
        priority=priority,
        status="CREATED",
        current_stage="CREATED",
        sku=items[0]["sku"],
        quantity=sum(int(item.get("quantity", 1)) for item in items),
        package_type=items[0].get("package_type", "tote"),
        weight=sum(float(item.get("weight", 0)) for item in items),
        source_location=items[0].get("source_location", source_location),
        destination=items[0].get("destination", destination),
        deadline=deadline,
    )
    db.add(order)
    db.flush()
    for item in items:
        db.add(
            OrderItem(
                order_id=order.id,
                project_id=project_id,
                sku=item["sku"],
                quantity=int(item.get("quantity", 1)),
                weight=float(item.get("weight", 0)),
                package_type=item.get("package_type", "tote"),
                source_location=item.get("source_location", source_location),
                destination=item.get("destination", destination),
            )
        )
    db.flush()
    return order


def cancel_order(db: Session, order: Order) -> Order:
    """Cancel: release reserved inventory (runtime handles inventory at sim time)."""
    if order.status in {"COMPLETED", "CANCELLED"}:
        raise ValueError(f"订单状态为 {order.status}，无法取消")
    order.status = "CANCELLED"
    order.completed_at = _utcnow()
    db.flush()
    return order


def soft_delete_order(db: Session, order: Order) -> Order:
    """Soft delete: only for not-yet-executed orders (CREATED)."""
    if order.status != "CREATED":
        raise ValueError(f"订单正在执行（{order.status}），只能取消不能删除")
    order.deleted_at = _utcnow()
    db.flush()
    return order


# ============================================================
# Alerts
# ============================================================

ALERT_LEVELS = ("info", "warning", "error", "critical")


def serialize_alert(alert: Alert) -> dict[str, Any]:
    return {
        "id": alert.id,
        "project_id": alert.project_id,
        "run_id": alert.run_id,
        "alert_type": alert.alert_type,
        "level": alert.level,
        "status": alert.status,
        "source_type": alert.source_type,
        "source_id": alert.source_id,
        "message": alert.message,
        "payload": alert.payload,
        "created_at": alert.created_at.isoformat() if alert.created_at else None,
        "updated_at": alert.updated_at.isoformat() if alert.updated_at else None,
        "resolved_at": alert.resolved_at.isoformat() if alert.resolved_at else None,
    }


def create_alert(
    db: Session,
    project_id: str,
    *,
    alert_type: str,
    level: str = "warning",
    message: str,
    run_id: str | None = None,
    source_type: str = "simulation",
    source_id: str | None = None,
    payload: dict[str, Any] | None = None,
) -> Alert:
    """Create an alert (dedup: same type+source while OPEN is not duplicated)."""
    if level not in ALERT_LEVELS:
        level = "warning"
    existing = (
        db.query(Alert)
        .filter(
            Alert.project_id == project_id,
            Alert.alert_type == alert_type,
            Alert.source_id == source_id,
            Alert.status == "OPEN",
        )
        .first()
    )
    if existing:
        return existing
    alert = Alert(
        project_id=project_id,
        run_id=run_id,
        alert_type=alert_type,
        level=level,
        status="OPEN",
        source_type=source_type,
        source_id=source_id,
        message=message,
        payload=payload or {},
    )
    db.add(alert)
    db.flush()
    return alert


def transition_alert(db: Session, alert: Alert, action: str) -> Alert:
    """ACK / RESOLVE / IGNORE state machine."""
    if action == "ack":
        if alert.status == "OPEN":
            alert.status = "ACKNOWLEDGED"
    elif action == "resolve":
        alert.status = "RESOLVED"
        alert.resolved_at = _utcnow()
    elif action == "ignore":
        alert.status = "IGNORED"
        alert.resolved_at = _utcnow()
    else:
        raise ValueError(f"未知告警操作: {action}")
    db.flush()
    return alert


def query_orders(
    db: Session,
    project_id: str,
    *,
    page: int = 1,
    page_size: int = 20,
    status: str | None = None,
    order_type: str | None = None,
    priority: int | None = None,
    sku: str | None = None,
    search: str | None = None,
    sort: str | None = None,
    # 双口径隔离（P1-18）：operational_real 排除 synthetic 仿真补齐订单（正式运营看板）
    scope: str = "simulation_all",
) -> tuple[list[Order], int]:
    q = db.query(Order).filter(Order.project_id == project_id, Order.deleted_at.is_(None))
    if scope == "operational_real":
        q = q.filter(Order.synthetic.is_(False))
    if status:
        q = q.filter(Order.status == status)
    if order_type:
        q = q.filter(Order.type == order_type)
    if priority:
        q = q.filter(Order.priority == priority)
    if sku:
        q = q.filter(Order.sku == sku)
    if search:
        like = f"%{search}%"
        q = q.filter(or_(Order.order_no.like(like), Order.sku.like(like)))
    total = q.count()
    order_by = Order.created_at.desc()
    if sort == "priority":
        order_by = Order.priority.desc()
    elif sort == "deadline":
        order_by = Order.deadline.asc()
    rows = q.order_by(order_by).offset((page - 1) * page_size).limit(page_size).all()
    return rows, total


def query_alerts(
    db: Session,
    project_id: str,
    *,
    page: int = 1,
    page_size: int = 20,
    status: str | None = None,
    level: str | None = None,
    alert_type: str | None = None,
    device_id: str | None = None,
) -> tuple[list[Alert], int]:
    q = db.query(Alert).filter(Alert.project_id == project_id)
    if status:
        q = q.filter(Alert.status == status)
    if level:
        q = q.filter(Alert.level == level)
    if alert_type:
        q = q.filter(Alert.alert_type == alert_type)
    if device_id:
        q = q.filter(Alert.source_id == device_id)
    total = q.count()
    rows = q.order_by(Alert.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return rows, total
