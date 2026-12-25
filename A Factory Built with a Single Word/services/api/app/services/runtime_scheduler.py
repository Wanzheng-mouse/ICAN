"""Authoritative background scheduler for warehouse simulations.

WebSocket consumers deliberately do not advance simulations.  A run therefore
continues when nobody is looking at it, and two viewers cannot advance the
same warehouse twice.  The scheduler owns ticking; sockets only subscribe to
published snapshots.
"""

from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import (
    SimulationCargoRecord,
    SimulationRun,
    SimulationRuntimeLease,
    SimulationRuntimeState,
    SimulationSnapshot,
    SimulationTaskRecord,
)
from app.services.simulation import simulation_service


def _utcnow() -> datetime:
    """Naive UTC now 鈥?compatible with SQLite-stored datetimes."""
    return datetime.now(UTC).replace(tzinfo=None)


def _sanitize_legacy_events(runtime: dict[str, Any]) -> None:
    """Cap oversized legacy sim_events messages so old runs stop bloating ticks."""
    events = runtime.get("sim_events")
    if not isinstance(events, list) or not events:
        return
    if len(events) > 500:
        events = events[-500:]
        runtime["sim_events"] = events
    for ev in events:
        if not isinstance(ev, dict):
            continue
        msg = ev.get("message")
        if isinstance(msg, str) and len(msg) > 240:
            ev["message"] = msg[:240]


def hydrate_runtime(db: Session, run: SimulationRun) -> dict[str, Any]:
    """Attach runtime to a run only for the duration of an engine operation."""
    state = db.get(SimulationRuntimeState, run.id)
    config = deepcopy(run.config or {})
    if state is not None:
        runtime = deepcopy(state.runtime)
        _sanitize_legacy_events(runtime)
        config["runtime_snapshot"] = runtime
        config["initial_runtime_snapshot"] = deepcopy(state.initial_runtime)
    run.config = config
    return config.get("runtime_snapshot", {})


def persist_runtime(db: Session, run: SimulationRun) -> SimulationRuntimeState:
    """Upsert mutable state, then remove it from the run configuration JSON."""
    config = dict(run.config or {})
    runtime = config.pop("runtime_snapshot", {})
    initial = config.pop("initial_runtime_snapshot", runtime)
    state = db.get(SimulationRuntimeState, run.id)
    if state is None:
        state = SimulationRuntimeState(
            simulation_id=run.id, runtime=runtime, initial_runtime=initial, revision=0
        )
        db.add(state)
    else:
        state.runtime = runtime
        if not state.initial_runtime:
            state.initial_runtime = initial
        state.revision += 1
    run.config = config
    return state


def snapshot_from_run(db: Session, run: SimulationRun) -> dict[str, Any]:
    """Serialize the latest durable runtime without advancing it."""
    elapsed = int((run.config or {}).get("elapsed", 0))
    hydrate_runtime(db, run)
    if elapsed <= 0:
        # No advancement needed: build tick from runtime without deep-copy
        # or persist_runtime.  This avoids pointless overhead for every new
        # WebSocket connection that joins an idle / completed simulation.
        runtime = (run.config or {}).get("runtime_snapshot", {})
        completed = sum(1 for t in runtime.get("tasks", []) if t.get("status") == "completed")
        # Use the latest persisted metrics when present; otherwise compute
        # them on the fly so the UI can still report real utilization /
        # completion numbers even on the first WebSocket connect.
        metrics = run.metrics or simulation_service._metrics(runtime)
        config_snapshot = run.config or {}
        workcell_map = (runtime.get("workcells") or {}).get("workcells") or {}
        def _route_target(robot: dict[str, Any]) -> dict[str, Any]:
            route = robot.get("route") or []
            if not route:
                return {}
            index = min(max(int(robot.get("target_index", 0)), 0), len(route) - 1)
            return route[index]
        tick: dict[str, Any] = {
            "type": "simulation_tick",
            "run_id": run.id,
            "project_id": run.project_id,
            "sequence": int(config_snapshot.get("tick_sequence", 0)),
            "attempt_id": config_snapshot.get("attempt_id"),
            "scenario_version": config_snapshot.get("scenario_version", 1),
            "server_time": datetime.now(UTC).isoformat(),
            "time": 0,
            "robots": [
                {
                    "id": r["id"],
                    "state": r["state"],
                    "battery": round(r["battery"], 1),
                    "x": round(r["x"], 2),
                    "y": round(r["y"], 2),
                    "heading": round(r["heading"], 4),
                    "route": r["route"],
                    "load_status": r["load_status"],
                    "task_id": r["task_id"],
                    "cargo_id": (r.get("cargo") or {}).get("id"),
                    "cargo_ids": [((r.get("cargo") or {}).get("id"))] if (r.get("cargo") or {}).get("id") else [],
                    "workcell_id": r.get("workcell_id"),
                    "station_id": (workcell_map.get(r.get("workcell_id")) or {}).get("station_id"),
                    "dock_state": (workcell_map.get(r.get("workcell_id")) or {}).get("dock_state"),
                    "target_x": _route_target(r).get("x"),
                    "target_y": _route_target(r).get("y"),
                    "route_version": int(r.get("route_version", 1)),
                    "name": r.get("name", r["id"]),
                    "type": r.get("type", "tote_amr"),
                    "completed_tasks": int(r.get("completed_tasks", 0)),
                    "distance": round(float(r.get("distance", 0.0)), 2),
                    "speed": round(float(r.get("speed", 0.0)), 3),
                    "is_blocked": r.get("state") in {"blocked", "stalled"},
                    "remaining_seconds": round(float(r.get("remaining", 0.0)), 2),
                    "path_strategy": r.get("path_strategy", "balanced"),
                    "station_wait_seconds": round(float(r.get("station_wait_seconds", 0.0)), 2),
                    "station_queue_wait_seconds": round(
                        float(r.get("station_queue_wait_seconds", 0.0)), 2
                    ),
                    "waiting_seconds": round(float(r.get("waiting_seconds", 0.0)), 2),
                }
                for r in runtime.get("robots", [])
            ],
            "tasks": {"total": len(runtime.get("tasks", [])), "completed": completed},
            "task_items": runtime.get("tasks", []),
            "cargos": runtime.get("cargos", []),
            "stations": runtime.get("stations", {}),
            "arm_states": [
                {
                    "id": arm.get("id"),
                    "station_id": arm.get("station_id"),
                    "state": str(arm.get("state", "idle")).lower(),
                    "phase": arm.get("phase", "HOME"),
                    "progress": float(arm.get("phase_progress", 0.0)),
                    "current_agv": arm.get("current_agv"),
                    "current_cargo": arm.get("current_cargo"),
                    "current_task_id": arm.get("current_task") or arm.get("current_task_id"),
                    "phase_duration": float(arm.get("phase_duration", 0.0)),
                    "load_count": arm.get("load_count", 0),
                    "unload_count": arm.get("unload_count", 0),
                }
                for arm in ((runtime.get("workcells") or {}).get("arms") or {}).values()
            ],
            "events": run.events or [],
            "metrics": metrics,
            "generated_at": datetime.now(UTC).isoformat(),
        }
        return tick
    tick = simulation_service.tick(run, elapsed)
    persist_runtime(db, run)
    return tick


def _upsert_projections(db: Session, run: SimulationRun, tick: dict[str, Any]) -> None:
    # Batch-load existing task and cargo records to avoid per-row queries
    # (previously 200+ queries per tick for large simulations).
    task_items = tick.get("task_items", [])
    cargo_items = tick.get("cargos", [])

    task_ids = [str(t.get("id", "")) for t in task_items if t.get("id")]
    cargo_ids = [str(c.get("id", "")) for c in cargo_items if c.get("id")]

    existing_tasks: dict[str, SimulationTaskRecord] = {}
    if task_ids:
        existing_tasks = {
            row.task_id: row
            for row in db.query(SimulationTaskRecord)
            .filter(
                SimulationTaskRecord.simulation_id == run.id,
                SimulationTaskRecord.task_id.in_(task_ids),
            )
            .all()
        }

    existing_cargos: dict[str, SimulationCargoRecord] = {}
    if cargo_ids:
        existing_cargos = {
            row.cargo_id: row
            for row in db.query(SimulationCargoRecord)
            .filter(
                SimulationCargoRecord.simulation_id == run.id,
                SimulationCargoRecord.cargo_id.in_(cargo_ids),
            )
            .all()
        }

    for task in task_items:
        task_id = str(task.get("id", ""))
        if not task_id:
            continue
        row = existing_tasks.get(task_id)
        if row is None:
            row = SimulationTaskRecord(
                simulation_id=run.id, task_id=task_id, status="pending", payload={}
            )
            db.add(row)
        row.status = str(task.get("status", "pending"))
        row.assigned_robot = task.get("assigned_robot")
        row.payload = deepcopy(task)

    for cargo in cargo_items:
        cargo_id = str(cargo.get("id", ""))
        if not cargo_id:
            continue
        row = existing_cargos.get(cargo_id)
        if row is None:
            row = SimulationCargoRecord(
                simulation_id=run.id, cargo_id=cargo_id, status="receiving", payload={}
            )
            db.add(row)
        row.status = str(cargo.get("status", "receiving"))
        row.location_id = cargo.get("location_id")
        row.payload = deepcopy(cargo)


def persist_tick(
    db: Session,
    run: SimulationRun,
    tick: dict[str, Any],
    *,
    keep_legacy_history: bool = False,
) -> bool:
    """Persist one engine tick and return whether the run just completed."""
    elapsed = int(tick["time"])
    previous_status = run.status
    run.metrics = deepcopy(tick["metrics"])
    # 任务完成事件（P1-19 轻量版）：与上一条记录的累计完成数对比，增量写 TASK_COMPLETED
    try:
        previous_elapsed = int((run.config or {}).get("elapsed") or 0)
        prev_completed = 0
        if previous_elapsed > 0 and previous_elapsed != elapsed:
            state = db.get(SimulationRuntimeState, run.id)
            if state and isinstance(state.runtime, dict):
                prev_completed = sum(
                    1 for t in state.runtime.get("tasks", []) if t.get("status") == "completed"
                )
        now_completed = sum(
            1 for t in (tick.get("tasks") or {}).get("items", []) if isinstance(t, dict) and t.get("status") == "completed"
        ) or int((tick.get("tasks") or {}).get("completed", 0))
        delta = max(0, now_completed - prev_completed)
        if delta > 0:
            record_business_event(
                db,
                project_id=run.project_id,
                simulation_id=run.id,
                event_type="TASK_COMPLETED",
                entity_type="task",
                entity_id=f"{run.id}:tick:{elapsed}",
                payload={"delta": delta, "sim_time": elapsed, "transition": "COMPLETED"},
            )
            update_metric_projection(db, run)
            db.commit()
    except Exception:  # noqa: BLE001  # 事件写入失败不阻塞 tick 持久化
        db.rollback()
    config = deepcopy(run.config or {})
    config["elapsed"] = elapsed
    history = list(config.get("metric_history", []))
    history.append(
        {
            "time": elapsed,
            **tick["metrics"],
            "completed_orders": tick["tasks"]["completed"],
        }
    )
    config["metric_history"] = history[-300:]
    # Older installs can still read this small compatibility history. New runs
    # use simulation_snapshots rather than growing an unbounded config JSON.
    if keep_legacy_history:
        snapshots = list(config.get("snapshot_history", []))
        snapshots.append(
            {
                "time": elapsed,
                "metrics": tick["metrics"],
                "tasks": tick["tasks"],
                "task_items": tick.get("task_items", []),
                "cargos": tick.get("cargos", []),
                "runtime": deepcopy(config.get("runtime_snapshot", {})),
            }
        )
        config["snapshot_history"] = snapshots[-20:]
    run.config = config
    state = persist_runtime(db, run)
    row = None
    # 降采样：快照表只保留每 SNAPSHOT_DOWNSAMPLE 仿真秒一条（报告/回放 1 分钟粒度足够；
    # runtime 完整状态仍每 tick 存 state 表，WebSocket 不受影响）
    if elapsed % SNAPSHOT_DOWNSAMPLE == 0:
        row = (
            db.query(SimulationSnapshot)
            .filter_by(simulation_id=run.id, elapsed=elapsed)
            .with_for_update()
            .one_or_none()
        )
        if row is None:
            try:
                with db.begin_nested():
                    row = SimulationSnapshot(simulation_id=run.id, elapsed=elapsed)
                    db.add(row)
                    db.flush()
            except IntegrityError:
                db.rollback()
                row = (
                    db.query(SimulationSnapshot).filter_by(simulation_id=run.id, elapsed=elapsed).one()
                )
        row.metrics = deepcopy(tick["metrics"])
        row.task_summary = deepcopy(tick["tasks"])
        row.runtime = deepcopy(state.runtime)
    # 快照保留策略：每 run 只保留最近 SNAPSHOT_KEEP_PER_RUN 条（防止无限增长）
    _prune_snapshots(db, run.id)
    _upsert_projections(db, run, tick)
    # 仿真事件 → 项目告警（Safety/Traffic 类事件投影为 Alert 实体）
    _project_alerts(db, run, tick)
    # 订单完成回写：runtime 订单 COMPLETED（全部 cargo SHIPPED）同步 DB Order 实体
    _sync_order_completions(db, run, tick)
    # 完成判定：订单流水线模式看订单完成率；legacy 模式看任务完成率。
    # 订单模式可能长期有 pending 订单任务，任务完成率会误导（legacy 任务先完成）。
    rate = float(tick["metrics"].get("completion_rate", 0))
    order_rate = float(tick["metrics"].get("order_completion_rate", 0))
    orders_total = int(tick["metrics"].get("orders_total", 0))
    completed = False
    if order_rate > 0 or orders_total > 0:
        # 订单模式，全部订单完成才算完成
        completed = orders_total > 0 and order_rate >= 1.0
    else:
        completed = rate >= 1
    if completed:
        run.status = "completed"
    return previous_status != "completed" and run.status == "completed"


def _sync_order_completions(db: Session, run: SimulationRun, tick: dict[str, Any]) -> None:
    """把 runtime 中已 COMPLETED 的订单回写到 DB Order 实体（唯一事实链闭环）。

    只有注入至 DB 的订单（带 db_order_id）才回写；引擎生成的仿真订单不回写。
    """
    try:
        from app.models import Order

        runtime_orders = (tick.get("orders") or []) if isinstance(tick, dict) else []
        completed = [
            o for o in runtime_orders if o.get("status") == "COMPLETED" and o.get("db_order_id")
        ]
        if not completed:
            return
        for order in completed:
            db_order = db.get(Order, order["db_order_id"])
            if db_order and db_order.status != "COMPLETED":
                db_order.status = "COMPLETED"
                db_order.current_stage = "COMPLETED"
                db_order.completed_at = _utcnow()
            # 统一业务事件账本（P1-21/D1）：订单完成 + 库存流水，幂等写入（P0-9）
            record_business_event(
                db,
                project_id=run.project_id,
                simulation_id=run.id,
                event_type="ORDER_COMPLETED",
                entity_type="order",
                entity_id=order["db_order_id"],
                payload={
                    "priority": order.get("priority"),
                    "type": order.get("type", "outbound"),
                    "sim_time": tick.get("time") if isinstance(tick, dict) else None,
                    "transition": "COMPLETED",
                },
            )
            for item in (order.get("items") or []):
                record_business_event(
                    db,
                    project_id=run.project_id,
                    simulation_id=run.id,
                    event_type="STOCK_MOVED",
                    entity_type="stock",
                    entity_id=f"{order['db_order_id']}:{item.get('sku') or 'SKU-UNKNOWN'}",
                    payload={
                        "order_id": order["db_order_id"],
                        "sku": item.get("sku"),
                        "quantity": item.get("quantity"),
                        "to": "outbound",
                        "transition": "OUTBOUND",
                    },
                )
        # 指标投影（P0-8）：与订单状态修改同一事务增量聚合
        update_metric_projection(db, run)
        db.commit()
    except Exception:  # noqa: BLE001  # 鍥炲啓澶辫触涓嶅奖鍝嶄豢鐪熸帹杩?
        db.rollback()


def record_business_event(
    db: Session,
    *,
    project_id: str,
    simulation_id: str | None,
    event_type: str,
    entity_type: str,
    entity_id: str,
    payload: dict | None = None,
    causation_id: str | None = None,
    correlation_id: str | None = None,
) -> bool:
    """幂等写入业务事件（P0-9）：(simulation_id, event_type, entity_id) 唯一。

    返回 False 表示重复事件（已存在，跳过——防重试/恢复重复入账）。
    调用方必须与订单/库存状态修改处于同一事务。
    """
    from app.models import BusinessEvent

    payload = payload or {}
    transition_key = str(
        payload.get("transition") or payload.get("status") or entity_id
    )
    key = f"{event_type}:{entity_id}:{transition_key}"
    existing = (
        db.query(BusinessEvent.id)
        .filter(
            BusinessEvent.simulation_id == simulation_id,
            BusinessEvent.event_type == event_type,
            BusinessEvent.entity_id == entity_id,
            BusinessEvent.idempotency_key == key,
        )
        .first()
    )
    if existing:
        return False
    # sequence：本 run 内单调递增（读最大 + 1；并发下由唯一键兜底）
    last_seq = (
        db.query(func.max(BusinessEvent.sequence))
        .filter(BusinessEvent.simulation_id == simulation_id)
        .scalar()
        or 0
    )
    db.add(
        BusinessEvent(
            project_id=project_id,
            simulation_id=simulation_id,
            event_type=event_type,
            entity_type=entity_type,
            entity_id=entity_id,
            payload={**payload, "recorded_at_sequence": last_seq + 1},
            sequence=last_seq + 1,
            idempotency_key=key,
            causation_id=causation_id,
            correlation_id=correlation_id or entity_id,
        )
    )
    return True


def update_metric_projection(db: Session, run: SimulationRun) -> None:
    """从事件账本增量聚合指标投影（P0-8）：events_consumed 为 checkpoint。

    订单完成、库存流水等事件落库的同一事务内调用；重放见 replay 端点。
    """
    from app.models import BusinessEvent, MetricProjection

    projection = db.get(MetricProjection, run.id)
    if projection is None:
        projection = MetricProjection(
            simulation_id=run.id,
            project_id=run.project_id,
        )
        db.add(projection)
        db.flush()
    events = (
        db.query(BusinessEvent)
        .filter(
            BusinessEvent.simulation_id == run.id,
            BusinessEvent.sequence > projection.events_consumed,
        )
        .order_by(BusinessEvent.sequence.asc())
        .all()
    )
    for event in events:
        if event.event_type == "ORDER_CREATED":
            projection.orders_total += 1
        elif event.event_type == "ORDER_COMPLETED":
            projection.orders_completed += 1
        elif event.event_type == "STOCK_MOVED":
            projection.stock_moved_count += 1
        elif event.event_type == "TASK_COMPLETED":
            projection.tasks_completed += 1
        projection.events_consumed = max(projection.events_consumed, event.sequence)


def replay_metric_projection(db: Session, run: SimulationRun) -> MetricProjection:
    """从事件 0 全量重放（P0-8）：验证投影与在线指标一致性。"""
    from app.models import MetricProjection

    projection = db.get(MetricProjection, run.id)
    if projection:
        db.delete(projection)
        db.flush()
    projection = MetricProjection(simulation_id=run.id, project_id=run.project_id)
    db.add(projection)
    db.flush()
    update_metric_projection(db, run)
    db.commit()
    return projection


SNAPSHOT_KEEP_PER_RUN = 60  # 每 run 保留最近 60 条快照（1 小时 @60s 粒度）
SNAPSHOT_DOWNSAMPLE = 60  # 快照表降采样：每 60 仿真秒写入一条（runtime 完整状态仍每 tick 存 state 表）


def _prune_snapshots(db: Session, simulation_id: str, keep: int = SNAPSHOT_KEEP_PER_RUN) -> int:
    """删除指定 run 超出的旧快照（保留最近 keep 条）。返回删除条数。"""
    try:
        ids = (
            db.query(SimulationSnapshot.id)
            .filter(SimulationSnapshot.simulation_id == simulation_id)
            .order_by(SimulationSnapshot.elapsed.desc())
            .offset(keep)
            .limit(100000)
            .all()
        )
        if not ids:
            return 0
        id_list = [row[0] for row in ids]
        deleted = db.query(SimulationSnapshot).filter(SimulationSnapshot.id.in_(id_list)).delete(synchronize_session=False)
        return int(deleted)
    except Exception:  # noqa: BLE001  # 清理失败不影响 tick
        db.rollback()
        return 0


def prune_all_snapshots(db: Session, keep: int = SNAPSHOT_KEEP_PER_RUN) -> dict[str, int]:
    """全库快照清理：每 run 保留最近 keep 条。返回 {run_id: 删除数}。"""
    run_ids = [row[0] for row in db.query(SimulationSnapshot.simulation_id).distinct().all()]
    total = 0
    per_run: dict[str, int] = {}
    for rid in run_ids:
        deleted = _prune_snapshots(db, rid, keep)
        if deleted:
            per_run[str(rid)] = deleted
            total += deleted
    db.commit()
    return {"total_deleted": total, "per_run": per_run}


def _project_alerts(db: Session, run: SimulationRun, tick: dict[str, Any]) -> None:
    """Project simulation events (SAFETY / TRAFFIC / errors) into the alerts table.

    Alerts are entities owned by the project; pages read them via
    /projects/{id}/alerts (never mocked).  Dedup by (type, source_id) while OPEN.
    """
    try:
        from app.models import Alert
        from app.services.business import create_alert

        events = tick.get("sim_events") or []
        for event in events:
            category = str(event.get("category", "SYSTEM"))
            message = str(event.get("message", ""))
            level = "warning"
            if category == "SAFETY" or any(term in message.lower() for term in ("emergency", "deadlock", "collision", "紧急", "死锁", "碰撞")):
                level = "error"
            elif category == "TRAFFIC" or any(term in message.lower() for term in ("congestion", "queue", "reservation", "拥堵", "排队", "预约")):
                level = "warning"
            # 鍙姇褰卞畨鍏?浜ら€氱被浜嬩欢涓哄憡璀︼紝閬垮厤姣忎釜浠诲姟浜嬩欢閮界敓鎴愬憡璀?
            if category not in {"SAFETY", "TRAFFIC"}:
                continue
            create_alert(
                db,
                run.project_id,
                alert_type=category,
                level=level,
                message=message,
                run_id=run.id,
                source_type="simulation",
                source_id=None,
                payload={"time": event.get("time")},
            )
        db.commit()
    except Exception:  # noqa: BLE001  # alert projection must never break ticking
        db.rollback()


class SimulationRuntimeScheduler:
    """One in-process runtime owner with fan-out queues for socket clients."""

    def __init__(self, interval_seconds: float = 1.0) -> None:
        self.interval_seconds = interval_seconds
        self._task: asyncio.Task[None] | None = None
        # Created again in start(): TestClient and reloaders may provide a new
        # event loop for every application lifespan.
        self._stopping: asyncio.Event | None = None
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = {}
        self.owner_id = f"runtime-{uuid4().hex}"

    def _acquire_lease(self, db: Session, simulation_id: str) -> bool:
        """Atomically acquire/renew a short database lease across API workers."""
        now = _utcnow()
        expires = now + timedelta(seconds=max(4.0, self.interval_seconds * 4))
        updated = (
            db.query(SimulationRuntimeLease)
            .filter(
                SimulationRuntimeLease.simulation_id == simulation_id,
                or_(
                    SimulationRuntimeLease.owner_id == self.owner_id,
                    SimulationRuntimeLease.expires_at < now,
                ),
            )
            .update(
                {"owner_id": self.owner_id, "expires_at": expires, "updated_at": now},
                synchronize_session=False,
            )
        )
        if updated:
            return True
        try:
            with db.begin_nested():
                db.add(
                    SimulationRuntimeLease(
                        simulation_id=simulation_id,
                        owner_id=self.owner_id,
                        expires_at=expires,
                    )
                )
                db.flush()
            return True
        except IntegrityError:
            return False

    async def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stopping = asyncio.Event()
        self._task = asyncio.create_task(self._run(), name="ican-simulation-runtime")

    async def stop(self) -> None:
        if self._stopping:
            self._stopping.set()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None
        self._stopping = None
        self._subscribers.clear()

    def subscribe(self, simulation_id: str) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=2)
        self._subscribers.setdefault(simulation_id, set()).add(queue)
        return queue

    def unsubscribe(self, simulation_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        subscribers = self._subscribers.get(simulation_id)
        if not subscribers:
            return
        subscribers.discard(queue)
        if not subscribers:
            self._subscribers.pop(simulation_id, None)

    def publish(self, simulation_id: str, tick: dict[str, Any]) -> None:
        for queue in tuple(self._subscribers.get(simulation_id, set())):
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                queue.put_nowait(tick)
            except asyncio.QueueFull:
                pass

    def _startup_prune(self) -> None:
        try:
            with SessionLocal() as db:
                prune_all_snapshots(db)
        except Exception:  # noqa: BLE001
            pass

    def _tick_once(self) -> list[tuple[str, dict[str, Any]]]:
        """Run one scheduler pass off the asyncio event loop so HTTP stays responsive."""
        published: list[tuple[str, dict[str, Any]]] = []
        with SessionLocal() as db:
            runs = db.query(SimulationRun).filter(SimulationRun.status == "running").all()
            if not runs:
                return published
            dirty = False
            for run in runs:
                if not self._acquire_lease(db, run.id):
                    continue
                try:
                    hydrate_runtime(db, run)
                    elapsed = int((run.config or {}).get("elapsed", 0)) + 1
                    tick = simulation_service.tick(run, elapsed)
                    persist_tick(db, run, tick)
                    published.append((run.id, tick))
                    dirty = True
                except Exception as exc:  # noqa: BLE001
                    # One transient SQLite lock must not permanently kill an active run.
                    db.rollback()
                    exc_name = type(exc).__name__.lower()
                    exc_msg = str(exc).lower()
                    if "operationalerror" in exc_name or "database is locked" in exc_msg or "busy" in exc_msg:
                        continue
                    run.status = "error"
                    run.events = [
                        *(run.events or [])[-49:],
                        {"type": "scheduler_error", "severity": "error", "description": str(exc)[:240]},
                    ]
                    dirty = True
            if dirty:
                db.commit()
        return published

    async def _run(self) -> None:
        stopping = self._stopping
        if stopping is None:
            return
        # 启动时全库快照清理（放到工作线程，避免阻塞事件循环）
        await asyncio.to_thread(self._startup_prune)
        while not stopping.is_set():
            published = await asyncio.to_thread(self._tick_once)
            for run_id, tick in published:
                self.publish(run_id, tick)
            try:
                await asyncio.wait_for(stopping.wait(), timeout=self.interval_seconds)
            except TimeoutError:
                continue


runtime_scheduler = SimulationRuntimeScheduler()
