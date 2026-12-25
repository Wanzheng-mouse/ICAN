"""Project business endpoints: orders CRUD + alerts + metrics summary.

Phase 1-4 of the system-level integration:
- Orders: full CRUD + cancel + soft delete + bulk import/export (JSON)
- Alerts: list + ACK/RESOLVE/IGNORE (state machine in service layer)
- Metrics summary: project-level aggregates from latest simulation runs
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.domain import get_current_user, require_project_access
from app.models import Alert, Order, OrderItem, Project, User
from app.services.business import (
    cancel_order,
    create_alert,
    create_order,
    query_alerts,
    query_orders,
    serialize_alert,
    serialize_order,
    soft_delete_order,
    transition_alert,
)
from app.shared import PREFIX

router = APIRouter()


# ---------------- DTO ----------------

class OrderItemIn(BaseModel):
    sku: str = Field(min_length=1, max_length=64)
    quantity: int = Field(ge=1, le=100000)
    weight: float = Field(default=0.0, ge=0)
    package_type: str = Field(default="tote", max_length=32)
    source_location: str = Field(default="storage", max_length=64)
    destination: str = Field(default="outbound", max_length=64)


class OrderCreate(BaseModel):
    type: str = Field(default="outbound", pattern="^(inbound|outbound)$")
    priority: int = Field(default=3, ge=1, le=5)
    items: list[OrderItemIn] = Field(default_factory=list, max_length=50)
    deadline: str | None = None
    source_location: str = Field(default="storage", max_length=64)
    destination: str = Field(default="outbound", max_length=64)


class OrderUpdate(BaseModel):
    priority: int | None = Field(default=None, ge=1, le=5)
    deadline: str | None = None
    status: str | None = None


class AlertAction(BaseModel):
    action: str = Field(pattern="^(ack|resolve|ignore)$")


# ---------------- Orders ----------------

@router.get(f"{PREFIX}/projects/{{project_id}}/orders", tags=["business"])
def list_orders(
    project_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = None,
    type: str | None = None,
    priority: int | None = None,
    sku: str | None = None,
    search: str | None = None,
    sort: str | None = None,
    scope: str = Query("simulation_all", pattern="^(simulation_all|operational_real)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    require_project_access(project_id, user, db)
    rows, total = query_orders(
        db, project_id, page=page, page_size=page_size, status=status,
        order_type=type, priority=priority, sku=sku, search=search, sort=sort,
        scope=scope,
    )
    return {
        "items": [serialize_order(o) for o in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "scope": scope,
        "scope_note": "simulation_all 含仿真补齐订单（压力测试）；operational_real 仅正式业务订单（运营看板）",
    }


@router.get(f"{PREFIX}/projects/{{project_id}}/orders/{{order_id}}", tags=["business"])
def get_order(
    project_id: str,
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    require_project_access(project_id, user, db)
    order = db.get(Order, order_id)
    if order is None or order.project_id != project_id or order.deleted_at is not None:
        raise HTTPException(status_code=404, detail="订单不存在")
    items = db.query(OrderItem).filter(OrderItem.order_id == order_id).all()
    return serialize_order(order, items)


@router.post(f"{PREFIX}/projects/{{project_id}}/orders", status_code=201, tags=["business"])
def create_project_order(
    project_id: str,
    payload: OrderCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    require_project_access(project_id, user, db, write=True)
    deadline = None
    if payload.deadline:
        deadline = datetime.fromisoformat(payload.deadline.replace("Z", "+00:00")).replace(tzinfo=None)
    order = create_order(
        db,
        project_id,
        order_type=payload.type,
        priority=payload.priority,
        items=[item.model_dump() for item in payload.items],
        deadline=deadline,
        source_location=payload.source_location,
        destination=payload.destination,
    )
    db.commit()
    db.refresh(order)
    items = db.query(OrderItem).filter(OrderItem.order_id == order.id).all()
    return serialize_order(order, items)


@router.put(f"{PREFIX}/projects/{{project_id}}/orders/{{order_id}}", tags=["business"])
def update_order(
    project_id: str,
    order_id: str,
    payload: OrderUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    require_project_access(project_id, user, db, write=True)
    order = db.get(Order, order_id)
    if order is None or order.project_id != project_id or order.deleted_at is not None:
        raise HTTPException(status_code=404, detail="订单不存在")
    if payload.priority is not None:
        order.priority = payload.priority
    if payload.deadline is not None:
        order.deadline = datetime.fromisoformat(payload.deadline.replace("Z", "+00:00")).replace(tzinfo=None)
    if payload.status is not None:
        from app.services.business import can_transition_order
        if not can_transition_order(order.status, payload.status):
            raise HTTPException(status_code=409, detail=f"非法状态转换: {order.status} → {payload.status}")
        order.status = payload.status
        order.current_stage = payload.status
    db.commit()
    db.refresh(order)
    return serialize_order(order)


@router.delete(f"{PREFIX}/projects/{{project_id}}/orders/{{order_id}}", tags=["business"])
def delete_order(
    project_id: str,
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    require_project_access(project_id, user, db, write=True)
    order = db.get(Order, order_id)
    if order is None or order.project_id != project_id or order.deleted_at is not None:
        raise HTTPException(status_code=404, detail="订单不存在")
    try:
        soft_delete_order(db, order)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    db.commit()
    return {"ok": True, "id": order_id}


@router.post(f"{PREFIX}/projects/{{project_id}}/orders/{{order_id}}/cancel", tags=["business"])
def cancel_order_endpoint(
    project_id: str,
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    require_project_access(project_id, user, db, write=True)
    order = db.get(Order, order_id)
    if order is None or order.project_id != project_id or order.deleted_at is not None:
        raise HTTPException(status_code=404, detail="订单不存在")
    try:
        cancel_order(db, order)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    db.commit()
    db.refresh(order)
    return serialize_order(order)


@router.post(f"{PREFIX}/projects/{{project_id}}/orders/import", tags=["business"])
def import_orders(
    project_id: str,
    payload: dict[str, Any] = Body(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """批量导入订单。payload: {orders: [{type, priority, items:[...]}]}"""
    require_project_access(project_id, user, db, write=True)
    raw = payload.get("orders", [])
    created = []
    errors: list[dict[str, Any]] = []
    for index, row in enumerate(raw):
        try:
            order = create_order(
                db,
                project_id,
                order_type=str(row.get("type", "outbound")),
                priority=int(row.get("priority", 3)),
                items=row.get("items") or None,
                deadline=(
                    datetime.fromisoformat(row["deadline"].replace("Z", "+00:00")).replace(tzinfo=None)
                    if row.get("deadline")
                    else None
                ),
            )
            created.append(serialize_order(order))
        except Exception as exc:  # noqa: BLE001
            errors.append({"row": index, "error": str(exc)})
    db.commit()
    return {"created": created, "errors": errors}


# ---------------- Alerts ----------------

@router.get(f"{PREFIX}/projects/{{project_id}}/alerts", tags=["business"])
def list_alerts(
    project_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = None,
    level: str | None = None,
    alert_type: str | None = None,
    device_id: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    require_project_access(project_id, user, db)
    rows, total = query_alerts(
        db, project_id, page=page, page_size=page_size,
        status=status, level=level, alert_type=alert_type, device_id=device_id,
    )
    return {"items": [serialize_alert(a) for a in rows], "total": total, "page": page, "page_size": page_size}


@router.post(f"{PREFIX}/projects/{{project_id}}/alerts/{{alert_id}}", tags=["business"])
def act_on_alert(
    project_id: str,
    alert_id: str,
    payload: AlertAction,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    require_project_access(project_id, user, db, write=True)
    alert = db.get(Alert, alert_id)
    if alert is None or alert.project_id != project_id:
        raise HTTPException(status_code=404, detail="告警不存在")
    try:
        transition_alert(db, alert, payload.action)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    db.commit()
    db.refresh(alert)
    return serialize_alert(alert)


# ---------------- Metrics Summary ----------------

@router.get(f"{PREFIX}/projects/{{project_id}}/metrics/summary", tags=["business"])
def metrics_summary(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """项目级运营/设备/安全/能源指标汇总（来自最新仿真 run 的 metrics）。"""
    require_project_access(project_id, user, db)
    from app.models import SimulationRun
    run = (
        db.query(SimulationRun)
        .filter(SimulationRun.project_id == project_id)
        .order_by(SimulationRun.created_at.desc())
        .first()
    )
    m: dict[str, Any] = {}
    if run and run.metrics:
        m = run.metrics or {}
    # 订单指标：优先来自最新 Run 的 runtime metrics（唯一事实链）；
    # 无 Run 或 Run 无订单时用 DB 实体兜底。
    runtime_completed = int(m.get("orders_completed", -1))
    runtime_released = int(m.get("orders_released", -1))
    if runtime_completed >= 0 and runtime_released >= 0:
        orders_total = runtime_released
        orders_completed = runtime_completed
    else:
        orders_total = db.query(Order).filter(Order.project_id == project_id, Order.deleted_at.is_(None)).count()
        orders_completed = (
            db.query(Order).filter(Order.project_id == project_id, Order.deleted_at.is_(None), Order.status == "COMPLETED").count()
        )
    alerts_open = db.query(Alert).filter(Alert.project_id == project_id, Alert.status == "OPEN").count()
    return {
        "orders_total": orders_total,
        "orders_completed": orders_completed,
        "order_completion_rate": round(orders_completed / max(orders_total, 1), 4),
        "orders_released": int(m.get("orders_released", orders_total)),
        "alerts_open": alerts_open,
        "completion_rate": float(m.get("completion_rate", 0)),
        "throughput_per_hour": float(m.get("item_throughput_per_hour", m.get("throughput_per_hour", 0))),
        "item_throughput_per_hour": float(m.get("item_throughput_per_hour", 0)),
        "shipped_units": int(m.get("shipped_units", 0)),
        "inbound_units": int(m.get("inbound_units", 0)),
        "simulation_time": float(m.get("simulation_time", 0)),
        "device_utilization": float(m.get("device_utilization", 0)),
        "agv_idle_rate": float(m.get("agv_idle_rate", 0)),
        "avg_battery": float(m.get("avg_battery", 0)),
        "average_battery": float(m.get("avg_battery", 0)),  # 兼容旧 key
        "arm_utilization_rate": float(m.get("arm_utilization_rate", 0)),
        "arm_load_count": int(m.get("arm_load_count", 0)),
        "arm_unload_count": int(m.get("arm_unload_count", 0)),
        "total_inventory": int(m.get("total_inventory", 0)),
        "reserved_inventory": int(m.get("reserved_inventory", 0)),
        "rack_occupancy_rate": float(m.get("rack_occupancy_rate", 0)),
        "energy": float(m.get("energy", 0)),
        "energy_total_kwh": float(m.get("energy_total_kwh", m.get("energy", 0))),
        "congestion_count": int(m.get("congestion_count", 0)),
        "deadlock_count": int(m.get("deadlock_count", 0)),
        "collision_avoided": int(m.get("collision_avoided", 0)),
        "latest_run_id": run.id if run else None,
        "latest_run_status": run.status if run else None,
    }
