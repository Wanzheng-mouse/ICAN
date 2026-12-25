"""Simulation endpoints (formerly in main.py)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db, new_id
from app.domain import (
    get_current_user,
    latest_scenario_version,
    record_audit,
    require_project_access,
    require_scenario_access,
    require_simulation_access,
)
from app.models import (
    Notification,
    SimulationCargoRecord,
    SimulationEventRecord,
    SimulationRun,
    SimulationSnapshot,
    SimulationTaskRecord,
    User,
)
from app.schemas import AnomalyCreate, SimulationControl, SimulationCreate, SimulationRead
from app.services.runtime_scheduler import hydrate_runtime, persist_runtime, persist_tick, snapshot_from_run
from app.services.simulation import simulation_service
from app.shared import PREFIX

router = APIRouter()


@router.post(
    f"{PREFIX}/simulations", response_model=SimulationRead, status_code=201, tags=["simulations"]
)
def create_simulation(
    payload: SimulationCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> SimulationRun:
    require_project_access(payload.project_id, user, db, write=True)
    scenario = require_scenario_access(payload.scenario_id, user, db)
    if scenario.project_id != payload.project_id:
        raise HTTPException(status_code=400, detail="场景不属于指定项目")
    # 尊重调用方显式指定的 order_count（由 schema 限定 1..1000），
    # 不再静默覆写为需求画像的 daily_orders（避免小规模测试意外注入数千条补齐订单）。
    run = simulation_service.create(
        payload,
        scenario_data=scenario.data,
        scenario_version=latest_scenario_version(db, scenario.id),
        # 服务端唯一路网（P0-5）：场景保存时生成，仿真 A* 只消费此图
        navigation_graph=scenario.navigation_graph,
    )
    # ===== 预规划（P0-2）：先注入并固化订单集，再基于最终订单集合生成 TaskPlan V1，
    #     保证计划与进入仿真的订单一致（同一事务提交） =====
    db.add(run)
    db.flush()
    # 订单注入：项目 DB 活跃订单 → 当前 Run 的 runtime（唯一事实链）
    # Orders 页面创建的订单实体进入本 Run 参与仿真；完成后回写 DB。
    # 未进入任何 Run 的订单不会计入完成率（releasedOrders 只算本 Run 内订单）。
    inject_project_orders(db, run, payload.order_count)
    # 生成 order_set_hash 并固化到 run.config（供版本对比/回滚校验）
    order_ids = sorted(
        str(o.get("id")) for o in (run.config or {}).get("runtime_snapshot", {}).get("orders", [])
    )
    import hashlib

    config = run.config or {}
    config["order_set_hash"] = hashlib.sha256("|".join(order_ids).encode()).hexdigest()[:16]
    run.config = config
    _build_task_plan(db, run)
    persist_runtime(db, run)
    record_audit(db, user, "simulation.create", "simulation", run.id, payload.model_dump())
    db.commit()
    db.refresh(run)
    return run


def _build_task_plan(db: Session, run: SimulationRun) -> "TaskPlan":
    """生成正式 TaskPlan（C2）：逐任务依赖图 + 计划路由 + 时间窗 + 资源分配 + 校验。

    回答审查中"为什么分给该 AGV / 前后依赖 / 时间窗 / 计划版本"四问：
    - dependencies：同一订单内的段任务线性依赖（如 PICKUP → TRANSPORT）
    - assigned_agv：按"就近 + 电量 + 类型匹配"预分配（运行时调度仍以实际状态为准）
    - time_window：基于 release_at + 段估算时长的计划窗口
    - validation：资源数量/负载/类型匹配校验，保证"通过校验 ≠ 可运行"的边界诚实化
    """
    from app.models import TaskPlan, TaskPlanVersion

    tasks, validation, explanations, dependency_summary, resource_summary, planned_metrics = _plan_payload(run)
    config = run.config or {}
    graph_hash = ((run.config or {}).get("runtime_snapshot") or {}).get("navigation", {}).get("graph", {}).get("graph_hash")
    plan = TaskPlan(
        project_id=run.project_id,
        simulation_id=run.id,
        task_count=len(tasks),
        order_count=int(planned_metrics.get("order_count") or 0),
        resource_summary=resource_summary,
        dependency_summary=dependency_summary,
        planned_metrics=planned_metrics,
    )
    db.add(plan)
    db.flush()
    plan_version = TaskPlanVersion(
        plan_id=plan.id,
        project_id=run.project_id,
        simulation_id=run.id,
        version=1,
        tasks=tasks,
        validation=validation,
        explanations=explanations,
        change_summary="初始计划（仿真创建时自动生成）",
        source="auto",
        # 版本依赖指纹（P1-14）：上游场景/路网/订单集
        graph_version_id=graph_hash,
        scene_version_id=str(config.get("scenario_version") or "") or None,
        order_set_hash=config.get("order_set_hash"),
    )
    db.add(plan_version)
    return plan


def _plan_payload(
    run: "SimulationRun",
) -> tuple[list[dict], dict, list[dict], dict, dict, dict]:
    """纯函数：由 run.runtime 生成 逐任务 + 校验 + 解释 + 摘要（不触碰 DB）。

    供初始创建与 regenerate 复用，保证两处生成逻辑一致（C2）。
    路线（P0-4）：基于服务端 navigation_graph 的 BFS 节点/边路径，空路由仅同节点作业合法。
    """
    config = run.config or {}
    runtime = config.get("runtime_snapshot") or {}
    orders = runtime.get("orders", [])
    robots = runtime.get("robots", [])
    arms = runtime.get("workcells", {}).get("arms", {})
    pick_stations = runtime.get("workcells", {}).get("stations", {})

    # 服务端路网（P0-4/P0-6）：BFS 尊重边方向；无图时路由留空并记 warning
    graph = (runtime.get("navigation") or {}).get("graph") or {}
    graph_nodes = graph.get("nodes") or []
    graph_edges = graph.get("edges") or []
    berths = graph.get("berths") or []
    adjacency: dict[str, list[str]] = {}
    edge_by_pair: dict[tuple[str, str], str] = {}
    for edge in graph_edges:
        frm, to = edge.get("from"), edge.get("to")
        if not frm or not to:
            continue
        adjacency.setdefault(frm, []).append(to)
        edge_by_pair[(frm, to)] = edge.get("id")
        if edge.get("direction") == "two_way":
            adjacency.setdefault(to, []).append(frm)
            edge_by_pair[(to, frm)] = edge.get("id")
    berth_by_role: dict[str, dict] = {}
    for berth in berths:
        berth_by_role.setdefault(str(berth.get("role")), berth)

    def _bfs_route(start: str, goal: str) -> tuple[list[str], list[str]]:
        """BFS（按边方向）返回 (节点序列, 边序列)；不可达返回空列表。"""
        if start == goal:
            return [start], []
        if start not in adjacency or goal not in adjacency:
            return [], []
        from collections import deque

        queue = deque([start])
        visited = {start}
        parent: dict[str, str | None] = {start: None}
        edge_used: dict[str, str] = {}
        while queue:
            current = queue.popleft()
            if current == goal:
                break
            for nxt in adjacency.get(current, []):
                if nxt not in visited:
                    visited.add(nxt)
                    parent[nxt] = current
                    edge_used[nxt] = edge_by_pair.get((current, nxt), "")
                    queue.append(nxt)
        if goal not in parent:
            return [], []
        node_path: list[str] = []
        current = goal
        while current is not None:
            node_path.append(current)
            current = parent[current]
        node_path.reverse()
        edge_path = [edge_used[node_path[i]] for i in range(1, len(node_path)) if edge_used.get(node_path[i])]
        return node_path, edge_path

    def _route_for(task_kind: str, role: str) -> dict:
        """任务路由：起点 = 最近入场泊位（inbound），终点 = 目标角色泊位。"""
        if not graph_nodes:
            return {"nodes": [], "edges": []}
        goal_berth = berth_by_role.get(role) or berth_by_role.get("pick") or berth_by_role.get("storage")
        start_berth = berth_by_role.get("inbound") or berth_by_role.get("outbound") or (berths[0] if berths else None)
        if not start_berth or not goal_berth:
            return {"nodes": [], "edges": []}
        nodes, edges = _bfs_route(str(start_berth.get("node")), str(goal_berth.get("node")))
        return {"nodes": nodes, "edges": edges}

    unreachable_roles: set[str] = set()

    # ---- 逐任务生成：每订单 2 段（入/出库），含依赖、时间窗、预分配 ----
    tasks: list[dict] = []
    agv_loads: dict[str, int] = {str(r.get("id")): 0 for r in robots}
    agv_distances: dict[str, float] = {}  # 距订单释放点的直线距离（简化估计）
    task_index = 0
    for order in orders:
        order_id = order.get("id", "")
        order_type = order.get("type", "outbound")
        priority = int(order.get("priority") or 3)
        release_at = float(order.get("release_at") or 0)
        items = order.get("items") or []
        item_skus = ",".join(str(i.get("sku", "")) for i in items[:2])
        qty = sum(int(i.get("quantity") or 1) for i in items)
        # 单件重量默认 12kg（料箱典型值）；订单级 weight_kg 覆盖时直接采用
        unit_weight = float(order.get("weight_kg") or 12)
        weight_kg = int(unit_weight) * max(qty, 1)

        # 段 1：pickup（出库）或 receive（入库）
        seg1_kind = "pickup" if order_type == "outbound" else "receive"
        seg2_kind = "transport" if order_type == "outbound" else "putaway"
        seg1_id = f"T-{task_index + 1:03d}"
        seg2_id = f"T-{task_index + 2:03d}"
        task_index += 2

        # 预分配 AGV：优先电量充足 + 当前负载最少的（类型均为通用料箱车）
        candidate_agvs = [r for r in robots if (r.get("battery") or 100) >= 20]
        if not candidate_agvs:
            candidate_agvs = robots
        assigned_agv = min(
            candidate_agvs or [{}],
            key=lambda r: (agv_loads.get(str(r.get("id")), 0), -(r.get("battery") or 0)),
        ).get("id") if candidate_agvs else None
        if assigned_agv:
            agv_loads[str(assigned_agv)] += 1

        window_duration = 120.0 if priority >= 4 else 240.0
        seg1_route = _route_for(seg1_kind, "storage" if order_type == "outbound" else "inbound")
        seg2_route = _route_for(seg2_kind, "pick" if order_type == "outbound" else "storage")
        tasks.append(
            {
                "id": seg1_id,
                "order_id": order_id,
                "kind": seg1_kind,
                "sku": item_skus,
                "qty": qty,
                "weight_kg": weight_kg,
                "priority": priority,
                "dependencies": [],
                "assigned_agv": assigned_agv,
                "agv_required_type": "tote",
                "time_window": [round(release_at, 1), round(release_at + window_duration, 1)],
                "workcell": None,
                "workcell_role": None,
                # 计划路由（P0-4）：真实节点/边路径；空路由仅同节点作业合法
                "suggested_route": seg1_route,
            }
        )
        tasks.append(
            {
                "id": seg2_id,
                "order_id": order_id,
                "kind": seg2_kind,
                "sku": item_skus,
                "qty": qty,
                "weight_kg": weight_kg,
                "priority": priority,
                "dependencies": [seg1_id],  # 段 2 依赖段 1（同订单内）
                "assigned_agv": assigned_agv,
                "agv_required_type": "tote",
                "time_window": [round(release_at + window_duration, 1), round(release_at + window_duration * 2, 1)],
                "workcell": next(iter(pick_stations), None),
                "workcell_role": "pick" if order_type == "outbound" else "place",
                "suggested_route": seg2_route,
            }
        )

    # ---- 校验（PlanValidationResult）：资源数量 / 负载 / 类型 / 路线可达性 ----
    issues: list[dict] = []
    total_agv = len(robots)
    max_load_kg = max((int(r.get("payload_kg") or 150) for r in robots), default=150)
    if total_agv == 0:
        issues.append({"severity": "error", "message": "场景中没有 AGV，无法执行任何任务"})
    elif len(orders) > 0 and total_agv * 3 < len(tasks) * 2:
        issues.append(
            {"severity": "warning", "message": f"{len(tasks)} 个任务仅 {total_agv} 台 AGV，高峰期可能出现排队"}
        )
    if graph_nodes and tasks:
        empty_route_tasks = [t for t in tasks if not (t.get("suggested_route") or {}).get("nodes")]
        if empty_route_tasks:
            issues.append(
                {
                    "severity": "error" if len(empty_route_tasks) == len(tasks) else "warning",
                    "message": f"{len(empty_route_tasks)}/{len(tasks)} 个任务无计划路线（泊位/路网不可达），"
                    f"如 {empty_route_tasks[0]['id']}",
                }
            )
    heavy = [t for t in tasks if t["weight_kg"] > max_load_kg]
    if heavy:
        issues.append(
            {
                "severity": "error",
                "message": f"{len(heavy)} 个任务超过 AGV 最大载荷 {max_load_kg}kg（如 {heavy[0]['id']}）",
            }
        )
    if not orders:
        issues.append({"severity": "error", "message": "没有订单，任务计划为空"})
    else:
        # 出库/入库链路闭环检查
        has_pick = any(t["kind"] == "pickup" for t in tasks)
        has_put = any(t["kind"] == "putaway" for t in tasks)
        if has_pick and not any(t["kind"] == "transport" for t in tasks):
            issues.append({"severity": "error", "message": "出库链路不完整：缺少运输环节"})
        if has_put and not any(t["kind"] == "receive" for t in tasks):
            issues.append({"severity": "error", "message": "入库链路不完整：缺少收货环节"})
    validation_status = "valid" if not issues else ("warning" if all(i["severity"] == "warning" for i in issues) else "invalid")

    # ---- 可解释分配（为什么分给该 AGV）----
    explanations = [
        {
            "task_id": t["id"],
            "agv": t["assigned_agv"],
            "reason": "当前负载最低且电量充足（≥20%）" if t["assigned_agv"] else "无可用 AGV（全部电量不足或未配置）",
        }
        for t in tasks[:12]
    ]

    dependency_summary = {
        "chain": ["ORDER_RELEASE", "PICKUP", "TRANSPORT", "WORKCELL_HANDOFF", "PACK_SHIP"],
        "per_order_tasks": 2,
        "max_depth": 2,  # 同订单段依赖最长链
    }
    resource_summary = {
        "agv_required": min(max(total_agv, 1), len(tasks)) if tasks else 0,
        "arm_required": min(max(len(arms), 1), len(tasks)) if tasks else 0,
        "agv_available": total_agv,
        "arm_available": len(arms),
    }
    planned_metrics = {
        "order_count": len(orders),
        "estimated_tasks": len(tasks),
        "estimated_duration_seconds": max(60, len(tasks) * 25),
    }
    return (
        tasks,
        {"status": validation_status, "issues": issues},
        explanations,
        dependency_summary,
        resource_summary,
        planned_metrics,
    )


def inject_project_orders(db: Session, run: SimulationRun, order_count: int) -> None:
    from app.models import Order
    from app.services.orders import build_inventory

    config = run.config or {}
    runtime = config.get("runtime_snapshot") or {}
    if not runtime:
        return
    db_orders = (
        db.query(Order)
        .filter(
            Order.project_id == run.project_id,
            Order.deleted_at.is_(None),
            Order.synthetic.is_(False),
        )
        .order_by(Order.created_at.asc())
        .all()
    )
    from app.services.orders import create_orders
    now = float(runtime.get("time", 0))
    injected: list[dict[str, Any]] = []
    target_count = max(int(order_count), len(db_orders))
    # 1) DB 订单全部注入（回写 DB 的订单）
    for index, order in enumerate(db_orders[:target_count]):
        injected.append(
            {
                "id": order.id,
                "priority": int(order.priority),
                "items": [{"sku": order.sku or f"SKU-{1000 + index}", "quantity": int(order.quantity or 1)}],
                "type": order.type or "outbound",
                "status": "CREATED",
                "created_at": now,
                "release_at": now + index * 6.0,
                "deadline": now + index * 6.0 + 240.0,
                "reserved": False,
                "task_ids": [],
                "completed_at": None,
                "db_order_id": order.id,
            }
        )
    # 2) DB 订单不足 order_count 时，用引擎生成订单补齐规模（D2：落正式订单表 synthetic=1，
    #    使订单集合可追溯、可复现，报告/订单中心可区分 source=simulation_fill）
    fill_count = target_count - len(db_orders)
    if fill_count > 0:
        from app.models import BusinessEvent, Order

        for index, order in enumerate(create_orders(fill_count, int(run.config.get("random_seed", 42)) + 7)):
            db_order = Order(
                project_id=run.project_id,
                scene_id=run.scenario_id,
                order_no=f"SIM-{run.id[:8]}-{index + 1:04d}",
                type=order.get("type", "outbound"),
                priority=int(order["priority"]),
                status="CREATED",
                sku=order["items"][0]["sku"] if order["items"] else "SKU-FILL",
                quantity=sum(int(i.get("quantity") or 1) for i in order["items"]),
                weight=0.0,
                source_location="storage",
                destination="outbound",
                synthetic=True,
                source="simulation_fill",
            )
            db.add(db_order)
            db.flush()
            injected.append(
                {
                    "id": db_order.id,
                    "priority": int(order["priority"]),
                    "items": order["items"],
                    "type": order.get("type", "outbound"),
                    "status": "CREATED",
                    "created_at": now,
                    "release_at": now + (len(db_orders) + index) * 6.0,
                    "deadline": now + (len(db_orders) + index) * 6.0 + 240.0,
                    "reserved": False,
                    "task_ids": [],
                    "completed_at": None,
                    "db_order_id": db_order.id,
                    # 来源标记：仿真补齐订单（非项目业务订单，报告/订单中心可区分）
                    "source": "simulation_fill",
                }
            )
            from app.services.runtime_scheduler import record_business_event

            record_business_event(
                db,
                project_id=run.project_id,
                simulation_id=run.id,
                event_type="ORDER_CREATED",
                entity_type="order",
                entity_id=db_order.id,
                payload={
                    "source": "simulation_fill",
                    "type": order.get("type", "outbound"),
                    "priority": int(order["priority"]),
                    "transition": "CREATED",
                },
            )
    runtime["orders"] = injected
    runtime["inventory"] = build_inventory(injected)
    config["runtime_snapshot"] = runtime
    run.config = config
    # 指标投影（P0-8）：注入的 fill 订单事件立即可聚合
    try:
        from app.services.runtime_scheduler import update_metric_projection

        update_metric_projection(db, run)
    except Exception:  # noqa: BLE001  # 投影失败不影响订单注入
        pass


@router.get(
    f"{PREFIX}/simulations/{{simulation_id}}", response_model=SimulationRead, tags=["simulations"]
)
def get_simulation(
    simulation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> SimulationRun:
    return require_simulation_access(simulation_id, user, db)


@router.post(
    f"{PREFIX}/simulations/{{simulation_id}}/control",
    response_model=SimulationRead,
    tags=["simulations"],
)
def control_simulation(
    simulation_id: str,
    payload: SimulationControl,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SimulationRun:
    run = require_simulation_access(simulation_id, user, db, write=True)
    if payload.action == "start" and run.status in ("running", "completed"):
        hint = "仿真已完成，请使用 restart 开始新批次" if run.status == "completed" else "仿真正在运行中"
        raise HTTPException(status_code=409, detail=f"仿真处于「{run.status}」状态，无法重复启动：{hint}")
    # 从 runtime state 表恢复运行时（config 的 runtime_snapshot 已被 persist 移出）
    hydrate_runtime(db, run)
    if payload.action == "start":
        # Phase A2: 运行 SimulationPreflightChecker 采集结构化预检报告与审计记录。
        # 硬阻断策略统一由下方 _validate_plan_before_start → preflight.run_preflight 执行，
        # 避免两套 checker 对阻断边界产生冲突。
        from app.services.simulation_preflight import SimulationPreflightChecker
        checker = SimulationPreflightChecker(db)
        report = checker.run_all_preflight(
            simulation_id=simulation_id,
            project_id=run.project_id,
            scenario_id=run.scenario_id,
        )
        record_audit(
            db, user, "simulation.preflight",
            "simulation", run.id,
            {"overall_status": report.overall_status.value, "blocked": report.blocked,
             "checks": [c.to_dict() for c in report.checks]}
        )
        if report.blocked:
            from app.models import BusinessEvent
            exists_blocked = (
                db.query(BusinessEvent.id)
                .filter(
                    BusinessEvent.simulation_id == run.id,
                    BusinessEvent.event_type == "PREFLIGHT_BLOCKED",
                    BusinessEvent.entity_id == run.id,
                )
                .first()
            )
            if not exists_blocked:
                db.add(BusinessEvent(
                    project_id=run.project_id,
                    simulation_id=run.id,
                    event_type="PREFLIGHT_BLOCKED",
                    entity_type="simulation",
                    entity_id=run.id,
                    payload={"report": report.to_dict()}
                ))
        _validate_plan_before_start(db, run)
    run = simulation_service.control(run, payload.action)
    if payload.action == "restart":
        # A rerun is a fresh trial of the same reproducible run configuration.
        # Remove stale timeline/projection rows so reports and runtime panels
        # cannot mix the previous trial with the new one.
        for model in (
            SimulationSnapshot,
            SimulationTaskRecord,
            SimulationCargoRecord,
            SimulationEventRecord,
        ):
            db.query(model).filter(model.simulation_id == run.id).delete(synchronize_session=False)
    persist_runtime(db, run)
    record_audit(db, user, f"simulation.{payload.action}", "simulation", run.id)
    db.commit()
    db.refresh(run)
    return run


def _validate_plan_before_start(db: Session, run: SimulationRun) -> None:
    """P0-3/五十三：启动前 Preflight——P0 FAIL 禁止启动（含 Dock/图/哈希/设备）。"""
    from app.models import BusinessEvent, TaskPlan, TaskPlanVersion
    from app.services.preflight import run_preflight

    preflight = run_preflight(db, run)
    if preflight["status"] == "FAIL":
        failed = [c for c in preflight["checks"] if not c["passed"] and c["severity"] == "error"]
        raise HTTPException(
            status_code=409,
            detail={
                "code": "SIMULATION_PREFLIGHT_FAILED",
                "message": "启动前检查未通过",
                "checks": failed,
            },
        )
    plan = (
        db.query(TaskPlan)
        .filter(TaskPlan.simulation_id == run.id)
        .order_by(TaskPlan.created_at.desc())
        .first()
    )
    runtime_orders = (run.config or {}).get("runtime_snapshot", {}).get("orders") or []
    has_orders = bool(runtime_orders)
    if plan is None:
        if has_orders:
            # 有订单但无计划：历史 run 兼容——记录告警事件但不阻断（迁移期策略）
            db.add(
                BusinessEvent(
                    project_id=run.project_id,
                    simulation_id=run.id,
                    event_type="PLAN_MISSING",
                    entity_type="plan",
                    entity_id=run.id,
                    payload={"note": "legacy run 无 TaskPlan，调度按动态任务执行"},
                )
            )
        return
    if plan.status != "REVIEWED" and has_orders:
        raise HTTPException(
            status_code=409,
            detail="任务计划尚未审阅（DRAFT），请先确认计划后再启动仿真",
        )
    # 固化计划引用：调度器按此版本执行（runtime 任务带 plan_version 标记）
    current = (
        db.query(TaskPlanVersion)
        .filter(TaskPlanVersion.plan_id == plan.id, TaskPlanVersion.version == plan.current_version)
        .first()
    )
    config = run.config or {}
    runtime = config.get("runtime_snapshot") or {}
    runtime["plan_ref"] = {
        "plan_id": plan.id,
        "plan_version": plan.current_version,
        "plan_task_count": len(current.tasks) if current else 0,
        "activated_at": None,
    }
    config["runtime_snapshot"] = runtime
    run.config = config


@router.post(
    f"{PREFIX}/simulations/{{simulation_id}}/preflight",
    tags=["simulations"],
)
def run_preflight(
    simulation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """运行仿真前预检。

    在启动仿真前执行一系列检查，确保所有前置条件满足。
    返回预检报告，包含各项检查结果和整体状态。

    - 任何 P0 FAIL 都会阻止仿真启动
    - WARN 级别允许继续但会显示警告
    """
    from app.services.simulation_preflight import SimulationPreflightChecker

    run = require_simulation_access(simulation_id, user, db, write=False)

    checker = SimulationPreflightChecker(db)
    report = checker.run_all_preflight(
        simulation_id=simulation_id,
        project_id=run.project_id,
        scenario_id=run.scenario_id,
    )

    # 记录审计
    record_audit(
        db, user, "simulation.preflight",
        "simulation", run.id,
        {"overall_status": report.overall_status.value, "blocked": report.blocked}
    )
    db.commit()

    return report.to_dict()


@router.get(
    f"{PREFIX}/projects/{{project_id}}/preflight-summary",
    tags=["simulations"],
)
def get_preflight_summary(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """获取项目级预检汇总。

    返回项目中所有场景的预检状态汇总。
    """
    from app.models import Scenario, SimulationRun
    from app.services.simulation_preflight import SimulationPreflightChecker

    require_project_access(project_id, user, db)

    checker = SimulationPreflightChecker(db)
    scenarios = db.query(Scenario).filter(Scenario.project_id == project_id).all()

    summaries = []
    for scenario in scenarios:
        # 获取该场景的最新仿真
        latest_run = (
            db.query(SimulationRun)
            .filter(SimulationRun.scenario_id == scenario.id)
            .order_by(SimulationRun.created_at.desc())
            .first()
        )

        if latest_run:
            report = checker.run_all_preflight(
                simulation_id=latest_run.id,
                project_id=project_id,
                scenario_id=scenario.id,
            )
            summaries.append({
                "scenario_id": scenario.id,
                "scenario_name": scenario.name,
                "simulation_id": latest_run.id,
                "simulation_status": latest_run.status,
                "preflight_status": report.overall_status.value,
                "blocked": report.blocked,
                "check_count": len(report.checks),
                "fail_count": sum(1 for c in report.checks if c.status.value == "FAIL"),
                "warn_count": sum(1 for c in report.checks if c.status.value == "WARN"),
            })

    return {
        "project_id": project_id,
        "scenario_count": len(scenarios),
        "summaries": summaries,
    }


@router.post(
    f"{PREFIX}/simulations/{{simulation_id}}/anomalies",
    response_model=SimulationRead,
    tags=["simulations"],
)
def inject_anomaly(
    simulation_id: str,
    payload: AnomalyCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SimulationRun:
    run = require_simulation_access(simulation_id, user, db, write=True)
    run = simulation_service.add_anomaly(run, payload.type, payload.description)
    persist_runtime(db, run)
    db.commit()
    db.refresh(run)
    return run


@router.get(
    f"{PREFIX}/simulations/{{simulation_id}}/snapshot",
    response_model=dict[str, Any],
    tags=["simulations"],
)
def get_simulation_snapshot(
    simulation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Return the latest durable tick for reconnect compensation without advancing the run."""
    run = require_simulation_access(simulation_id, user, db)
    return snapshot_from_run(db, run)

@router.get(
    f"{PREFIX}/simulations/{{simulation_id}}/events",
    response_model=list[dict[str, Any]],
    tags=["simulations"],
)
def list_simulation_events(
    simulation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[dict[str, Any]]:
    """Return the durable event stream consumed by the runtime log and reports."""
    run = require_simulation_access(simulation_id, user, db)
    return list(run.events or [])


@router.post(
    f"{PREFIX}/simulations/{{simulation_id}}/tasks/{{task_id}}/reassign",
    response_model=SimulationRead,
    tags=["simulations"],
)
def reassign_simulation_task(
    simulation_id: str,
    task_id: str,
    payload: dict[str, Any] | None = Body(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SimulationRun:
    """Reassign a task to a different AGV or return it to the pending queue."""
    run = require_simulation_access(simulation_id, user, db, write=True)
    hydrate_runtime(db, run)
    body = payload or {}
    try:
        run = simulation_service.reassign_task(
            run, task_id, body.get("robot_id"), body.get("priority")
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"未找到资源：{exc}") from None
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    persist_runtime(db, run)
    record_audit(
        db,
        user,
        "simulation.reassign_task",
        "simulation",
        run.id,
        {"task_id": task_id, "robot_id": body.get("robot_id"), "priority": body.get("priority")},
    )
    db.commit()
    db.refresh(run)
    return run


@router.post(
    f"{PREFIX}/simulations/{{simulation_id}}/devices/{{robot_id}}/charge",
    response_model=SimulationRead,
    tags=["simulations"],
)
def charge_simulation_robot(
    simulation_id: str,
    robot_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SimulationRun:
    """Force an AGV into charging state immediately."""
    run = require_simulation_access(simulation_id, user, db, write=True)
    hydrate_runtime(db, run)
    try:
        run = simulation_service.charge_robot(run, robot_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"未找到机器人：{exc}") from None
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    persist_runtime(db, run)
    record_audit(db, user, "simulation.charge_robot", "simulation", run.id, {"robot_id": robot_id})
    db.commit()
    db.refresh(run)
    return run


@router.post(
    f"{PREFIX}/simulations/{{simulation_id}}/orders",
    response_model=SimulationRead,
    status_code=201,
    tags=["simulations"],
)
def create_simulation_order(
    simulation_id: str,
    payload: dict[str, Any] | None = Body(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SimulationRun:
    """Dynamically add a new order (task + cargo) to a running simulation."""
    run = require_simulation_access(simulation_id, user, db, write=True)
    hydrate_runtime(db, run)
    body = payload or {}
    run = simulation_service.add_order(
        run, priority=int(body.get("priority", 3)), kind=str(body.get("kind", "outbound"))
    )
    persist_runtime(db, run)
    record_audit(
        db,
        user,
        "simulation.add_order",
        "simulation",
        run.id,
        {"priority": body.get("priority", 3), "kind": body.get("kind", "outbound")},
    )
    db.commit()
    db.refresh(run)
    return run


@router.post(
    f"{PREFIX}/simulations/{{simulation_id}}/run-to-completion",
    response_model=SimulationRead,
    tags=["simulations"],
)
def run_simulation_to_completion(
    simulation_id: str,
    max_seconds: int = 3600,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SimulationRun:
    run = require_simulation_access(simulation_id, user, db, write=True)
    if run.status not in ("running", "created"):
        raise HTTPException(status_code=409, detail=f"仿真状态为「{run.status}」，无法运行到完成")
    hydrate_runtime(db, run)
    elapsed = int((run.config or {}).get("elapsed", 0))
    limit = elapsed + max(1, min(max_seconds, 86400))
    # 完成判定：订单模式看订单完成率，legacy 模式看任务完成率。
    # 订单模式中 legacy 任务会先完成导致 completion_rate 虚高，不能用作退出条件。
    def _run_done(metrics: dict) -> bool:
        order_rate = float(metrics.get("order_completion_rate", 0))
        orders_total = int(metrics.get("orders_total", 0))
        if orders_total > 0:
            return order_rate >= 1.0
        return float(metrics.get("completion_rate", 0)) >= 1

    while elapsed < limit and not _run_done(run.metrics or {}):
        elapsed = min(limit, elapsed + 60)
        hydrate_runtime(db, run)
        tick = simulation_service.tick(run, elapsed)
        persist_tick(db, run, tick)

    # 落定条件：订单跑完，或全部 legacy 任务跑完，均视为"无剩余工作"。
    # 循环退出仍用严格的 _run_done（避免订单模式下被虚高的 completion_rate 提前打断）；
    # 此处仅用于最终定态——若预算耗尽时任务已全部完成，说明已无工作可做，
    # 应判 completed 而不是误报 stopped（空场景注入的订单永远无法履约即属此类）。
    done = _run_done(run.metrics or {})
    tasks_done = float((run.metrics or {}).get("completion_rate", 0)) >= 1
    hit_limit = elapsed >= limit
    if done or tasks_done:
        run.status = "completed"
        db.add(
            Notification(
                id=new_id(),
                user_id=user.id,
                type="task",
                title="仿真运行已完成",
                content=f"仿真 {simulation_id[:8]} 已运行完成，可查看运行报告。",
                target_url=f"/report?simulationId={simulation_id}",
            )
        )
    elif hit_limit:
        # 预算耗尽仍未跑完：显式标记 stopped，避免调用方把"超时"误判成"仍在运行"。
        run.status = "stopped"
    record_audit(
        db,
        user,
        "simulation.run_to_completion",
        "simulation",
        run.id,
        {"elapsed": elapsed, "completed": done, "hit_limit": hit_limit},
    )
    db.commit()
    db.refresh(run)
    return run


@router.get(f"{PREFIX}/simulations/{{simulation_id}}/metrics-projection", tags=["simulations"])
def get_metrics_projection(
    simulation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """指标投影（P0-8）：从业务事件账本聚合的最终业务事实（报告/历史统一读此）。"""
    require_simulation_access(simulation_id, user, db)
    from app.models import MetricProjection

    projection = db.get(MetricProjection, simulation_id)
    if projection is None:
        return {
            "simulation_id": simulation_id,
            "source": "business_events",
            "events_consumed": 0,
            "orders_completed": 0,
            "orders_total": 0,
            "stock_moved_count": 0,
            "tasks_completed": 0,
            "note": "尚无事件消费（仿真未运行或未产生业务事件）",
        }
    return {
        "simulation_id": simulation_id,
        "source": projection.source,
        "events_consumed": projection.events_consumed,
        "orders_completed": projection.orders_completed,
        "orders_total": projection.orders_total,
        "stock_moved_count": projection.stock_moved_count,
        "tasks_completed": projection.tasks_completed,
        "updated_at": projection.updated_at.isoformat() if projection.updated_at else None,
    }


@router.post(f"{PREFIX}/simulations/{{simulation_id}}/metrics-projection/replay", tags=["simulations"])
def replay_metrics_projection(
    simulation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """从事件 0 全量重放（P0-8）：与在线指标一致性验证。"""
    require_simulation_access(simulation_id, user, db)
    from app.services.runtime_scheduler import replay_metric_projection

    run = db.get(SimulationRun, simulation_id)
    projection = replay_metric_projection(db, run)
    return {
        "status": "OK",
        "simulation_id": simulation_id,
        "events_consumed": projection.events_consumed,
        "orders_completed": projection.orders_completed,
        "orders_total": projection.orders_total,
        "stock_moved_count": projection.stock_moved_count,
        "tasks_completed": projection.tasks_completed,
        "note": "已从事件 0 重放，结果应与在线指标一致",
    }


@router.get(f"{PREFIX}/simulations/{{simulation_id}}/preflight", tags=["simulations"])
def simulation_preflight(
    simulation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """启动前检查（五十三~五十四）：P0 FAIL 禁止启动，UI 逐项展示。"""
    require_simulation_access(simulation_id, user, db)
    from app.services.preflight import run_preflight

    run = db.get(SimulationRun, simulation_id)
    return run_preflight(db, run)


@router.get(f"{PREFIX}/simulations/{{simulation_id}}/diagnosis", tags=["simulations"])
def simulation_diagnosis(
    simulation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """瓶颈诊断（方案五十七~五十九）：12 类规则，全部消费真实 Metrics。

    AI 只解释真实指标；结构化输出 summary/findings/rootCauses/
    affectedEntities/recommendedVariables/confidence。
    """
    require_simulation_access(simulation_id, user, db)
    from app.models import MetricProjection
    from app.services.diagnosis import diagnose

    run = db.get(SimulationRun, simulation_id)
    projection = db.get(MetricProjection, simulation_id)
    projection_read = {
        "orders_total": projection.orders_total if projection else 0,
        "orders_completed": projection.orders_completed if projection else 0,
    }
    result = diagnose(run.metrics or {}, projection_read)
    return {"simulation_id": simulation_id, **result}


@router.get(f"{PREFIX}/metrics/dictionary", tags=["simulations"])
def metrics_dictionary() -> dict[str, Any]:
    """KPI 口径字典（P1-22/D3）：全平台唯一口径，报告/仿真页/进化统一引用。

    同一指标在所有页面使用相同定义与计算来源，防止"数字都对、互相对不上"。
    """
    return {
        "item_throughput_per_hour": {
            "label": "货物吞吐量（件/小时）",
            "definition": "已完成货物件数 / 运行时长（小时），按运行时 orders/items 实际完成数统计",
            "source": "simulation metrics",
        },
        "order_throughput_per_hour": {
            "label": "订单吞吐量（单/小时）",
            "definition": "COMPLETED 订单数 / 运行时长（小时）；口径区别于任务完成率",
            "source": "simulation metrics",
        },
        "order_completion_rate": {
            "label": "订单完成率",
            "definition": "COMPLETED 订单 / 注入订单总数（含 simulation_fill 补齐订单，来源已标记）",
            "source": "simulation metrics",
        },
        "task_completion_rate": {
            "label": "任务完成率",
            "definition": "completed tasks / released tasks；legacy 合成任务带 synthetic 标记不计入订单口径",
            "source": "simulation metrics",
        },
        "average_wait_seconds": {
            "label": "订单平均等待（秒）",
            "definition": "订单从 release 到 COMPLETED 的平均时长；站点等待单独计 station_wait_seconds",
            "source": "simulation metrics",
        },
        "agv_utilization": {
            "label": "AGV 利用率",
            "definition": "AGV 非空闲时间 / 运行时长（含充电为可用但非作业）",
            "source": "simulation metrics",
        },
        "agv_idle_rate": {
            "label": "AGV 空驶率",
            "definition": "空载移动时间 / 总移动时间（载货运输为有效作业）",
            "source": "simulation metrics",
        },
        "arm_utilization_rate": {
            "label": "机械臂利用率",
            "definition": "机械臂 working 时长 / 运行时长（按工位绑定状态统计）",
            "source": "simulation metrics",
        },
        "congestion_count": {
            "label": "拥堵次数",
            "definition": "交通预约等待/让行触发的减速与停车次数（traffic metrics）",
            "source": "simulation traffic metrics",
        },
        "energy_per_completed_order": {
            "label": "单位订单能耗",
            "definition": "估算能耗（移动距离 × 系数）/ COMPLETED 订单数；未提供物理尺度时标注相对值",
            "source": "simulation metrics",
        },
        "order_cycle_time": {
            "label": "订单周期（秒）",
            "definition": "订单 release → COMPLETED 的时间，等同 average_wait_seconds 的口径",
            "source": "simulation metrics",
        },
    }


@router.get(f"{PREFIX}/simulations/{{simulation_id}}/task-plan", tags=["simulations"])
def get_task_plan(
    simulation_id: str,
    version: int | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """获取正式 TaskPlan（C3）：逐任务依赖/路由/时间窗/资源分配 + 校验 + 版本历史。"""
    require_simulation_access(simulation_id, user, db)
    from app.models import TaskPlan, TaskPlanVersion

    plan = (
        db.query(TaskPlan)
        .filter(TaskPlan.simulation_id == simulation_id)
        .order_by(TaskPlan.created_at.desc())
        .first()
    )
    if plan is None:
        return {"simulation_id": simulation_id, "status": "DRAFT", "task_count": 0, "note": "暂无预规划"}
    versions = (
        db.query(TaskPlanVersion)
        .filter(TaskPlanVersion.plan_id == plan.id)
        .order_by(TaskPlanVersion.version.asc())
        .all()
    )
    current = next(
        (v for v in versions if v.version == plan.current_version),
        (versions[-1] if versions else None),
    )
    # 计划引用（P0-3）：运行时是否已消费该计划；激活台账（P0-5）
    from app.models import PlanActivation, SimulationRuntimeState

    run = db.get(SimulationRun, simulation_id)
    runtime = (run.config or {}).get("runtime_snapshot") or {}
    if run:
        state = db.get(SimulationRuntimeState, run.id)
        if state and isinstance(state.runtime, dict):
            runtime = state.runtime
    plan_ref = runtime.get("plan_ref") or {}
    activations = (
        db.query(PlanActivation)
        .filter(PlanActivation.simulation_id == simulation_id)
        .order_by(PlanActivation.created_at.desc())
        .limit(10)
        .all()
    )
    return {
        "id": plan.id,
        "project_id": plan.project_id,
        "simulation_id": plan.simulation_id,
        "version": plan.current_version or plan.version,
        "revision": plan.revision,
        "status": plan.status,
        "task_count": plan.task_count,
        "order_count": plan.order_count,
        "resource_summary": plan.resource_summary,
        "dependency_summary": plan.dependency_summary,
        "planned_metrics": plan.planned_metrics,
        "created_at": plan.created_at.isoformat() if plan.created_at else None,
        "tasks": (current.tasks if current else []),
        "validation": (current.validation if current else {"status": "unknown", "issues": []}),
        "explanations": (current.explanations if current else []),
        "plan_ref": plan_ref,
        "activations": [
            {
                "from_version": a.from_version,
                "to_version": a.to_version,
                "status": a.status,
                "note": a.note,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in activations
        ],
        "versions": [
            {
                "version": v.version,
                "source": v.source,
                "change_summary": v.change_summary,
                "created_at": v.created_at.isoformat() if v.created_at else None,
                "order_set_hash": v.order_set_hash,
                "graph_version_id": v.graph_version_id,
                "scene_version_id": v.scene_version_id,
                "stale": v.stale,
            }
            for v in versions
        ],
    }


@router.post(f"{PREFIX}/simulations/{{simulation_id}}/task-plan/regenerate", tags=["simulations"])
def regenerate_task_plan(
    simulation_id: str,
    payload: dict[str, Any] | None = Body(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """重新生成计划并追加为新版本（与初始生成共用 _plan_payload，保证逻辑一致）。"""
    require_simulation_access(simulation_id, user, db)
    from app.models import TaskPlan, TaskPlanVersion

    run = db.get(SimulationRun, simulation_id)
    plan = (
        db.query(TaskPlan)
        .filter(TaskPlan.simulation_id == simulation_id)
        .order_by(TaskPlan.created_at.desc())
        .first()
    )
    if plan is None:
        raise HTTPException(status_code=404, detail="预规划不存在，无法重新生成")
    # 乐观锁（P1-15）：expected_revision 不匹配 → 409，前端刷新版本
    expected_revision = int((payload or {}).get("expected_revision") or 0)
    if expected_revision and expected_revision != plan.revision:
        raise HTTPException(
            status_code=409,
            detail=f"计划已被其他操作修改（当前 revision {plan.revision}），请刷新后重试",
        )
    # runtime 持久化在 state 表（persist_runtime 移出 config），生成计划前先恢复
    hydrate_runtime(db, run)
    tasks, validation, explanations, dependency_summary, resource_summary, planned_metrics = _plan_payload(run)
    next_version = plan.current_version + 1
    graph_hash = (run.config or {}).get("runtime_snapshot", {}).get("navigation", {}).get("graph", {}).get("graph_hash")
    new_version = TaskPlanVersion(
        plan_id=plan.id,
        project_id=plan.project_id,
        simulation_id=simulation_id,
        version=next_version,
        tasks=tasks,
        validation=validation,
        explanations=explanations,
        change_summary=str((payload or {}).get("note") or "重新生成"),
        source="auto",
        graph_version_id=graph_hash,
        scene_version_id=str((run.config or {}).get("scenario_version") or "") or None,
        order_set_hash=(run.config or {}).get("order_set_hash"),
    )
    db.add(new_version)
    plan.current_version = next_version
    plan.revision += 1
    plan.task_count = len(tasks)
    plan.order_count = int(planned_metrics.get("order_count") or 0)
    plan.resource_summary = resource_summary
    plan.dependency_summary = dependency_summary
    plan.planned_metrics = planned_metrics
    persist_runtime(db, run)  # runtime 回 state 表，保持 config 轻量
    db.commit()
    return {"status": "OK", "version": next_version, "note": "已重新生成计划（新版本）"}


@router.post(f"{PREFIX}/simulations/{{simulation_id}}/task-plan/rollback", tags=["simulations"])
def rollback_task_plan(
    simulation_id: str,
    payload: dict[str, Any] = Body(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """回滚到指定计划版本（P0-5 热切换）：

    - 在途任务继续按旧版完成（不打断运行）
    - 未领取（pending）任务原子切换到目标版本
    - 记录 PlanActivation 切换台账 + PLAN_ACTIVATED 事件
    - 切换完成后计划状态回到 DRAFT，需重新审阅
    """
    require_simulation_access(simulation_id, user, db)
    from app.models import BusinessEvent, PlanActivation, TaskPlan, TaskPlanVersion

    target = int((payload or {}).get("version") or 0)
    plan = (
        db.query(TaskPlan)
        .filter(TaskPlan.simulation_id == simulation_id)
        .order_by(TaskPlan.created_at.desc())
        .first()
    )
    if plan is None:
        raise HTTPException(status_code=404, detail="预规划不存在")
    existing = (
        db.query(TaskPlanVersion)
        .filter(TaskPlanVersion.plan_id == plan.id, TaskPlanVersion.version == target)
        .first()
    )
    if existing is None:
        raise HTTPException(status_code=404, detail=f"版本 {target} 不存在")
    from_version = plan.current_version
    # 订单集一致性：目标版本必须与当前 run 的订单集合一致（order_set_hash 比对）
    run = db.get(SimulationRun, simulation_id)
    config = run.config or {}
    if existing.order_set_hash and config.get("order_set_hash") and existing.order_set_hash != config.get("order_set_hash"):
        raise HTTPException(
            status_code=409,
            detail=f"目标版本 v{target} 基于不同订单集（{existing.order_set_hash} vs {config.get('order_set_hash')}），拒绝切换",
        )
    hydrate_runtime(db, run)
    runtime = (run.config or {}).get("runtime_snapshot") or {}
    # 未领取任务重映射：pending 任务按 order_id+kind 匹配目标版本任务
    target_by_key = {
        (t.get("order_id"), t.get("kind")): t.get("id")
        for t in (existing.tasks or [])
    }
    remapped = 0
    for task in runtime.get("tasks", []):
        if task.get("status") == "pending" and task.get("order_id"):
            new_id = target_by_key.get((task.get("order_id"), task.get("kind")))
            if new_id:
                task["plan_task_id"] = new_id
                remapped += 1
    runtime["plan_ref"] = {
        "plan_id": plan.id,
        "plan_version": target,
        "plan_task_count": len(existing.tasks or []),
        "activated_at": None,
        "from_version": from_version,
    }
    config = run.config or {}
    config["runtime_snapshot"] = runtime
    run.config = config
    persist_runtime(db, run)
    # 切换台账
    activation = PlanActivation(
        plan_id=plan.id,
        simulation_id=simulation_id,
        from_version=from_version,
        to_version=target,
        status="CUTOVER_COMPLETE",
        note=f"pending 任务重映射 {remapped} 个",
    )
    db.add(activation)
    db.add(
        BusinessEvent(
            project_id=run.project_id,
            simulation_id=run.id,
            event_type="PLAN_ACTIVATED",
            entity_type="plan",
            entity_id=plan.id,
            payload={"from_version": from_version, "to_version": target, "remapped_tasks": remapped},
        )
    )
    plan.current_version = target
    plan.status = "DRAFT"  # 回滚后需重新审阅
    db.commit()
    return {"status": "OK", "version": target, "remapped_tasks": remapped, "note": "已热切换到该版本（在途任务按旧版完成，需重新审阅）"}


@router.post(f"{PREFIX}/simulations/{{simulation_id}}/task-plan/review", tags=["simulations"])
def review_task_plan(
    simulation_id: str, payload: dict[str, Any] | None = Body(None),
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> dict[str, Any]:
    """用户审阅确认预规划（REVIEWED），确认后才建议启动仿真。"""
    require_simulation_access(simulation_id, user, db)
    from app.models import TaskPlan

    plan = (
        db.query(TaskPlan)
        .filter(TaskPlan.simulation_id == simulation_id)
        .order_by(TaskPlan.created_at.desc())
        .first()
    )
    if plan is None:
        raise HTTPException(status_code=404, detail="预规划不存在")
    plan.status = "REVIEWED"
    plan.source = str((payload or {}).get("source", "user_reviewed"))
    db.commit()
    return {"status": plan.status, "note": "预规划已确认"}


@router.get(f"{PREFIX}/simulations/{{simulation_id}}/agents", tags=["simulations"])
def list_simulation_agents(
    simulation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[dict]:
    require_simulation_access(simulation_id, user, db)
    hydrate_runtime(db, run := db.get(SimulationRun, simulation_id))
    runtime = (run.config or {}).get("runtime_snapshot", {})
    return [
        {
            "id": r.get("id"),
            "name": r.get("name", f"AGV-{r.get('id', '?')[:6]}"),
            "status": r.get("status", "idle"),
            "battery": r.get("battery", 100),
            "position": {"x": r.get("x", 0), "y": r.get("y", 0)},
            "task_id": r.get("task_id"),
            "completed_tasks": r.get("completed_tasks", 0),
            "total_distance": r.get("total_distance", 0),
        }
        for r in runtime.get("robots", [])
    ]


@router.get(f"{PREFIX}/simulations/{{simulation_id}}/health", tags=["simulations"])
def simulation_health_check(
    simulation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """SimulationHealthChecker：逐段链路自检（Order→Task→AGV→Workcell→Robot→Cargo→Shipping→Metrics）。

    每项输出 PASS / WARN / FAIL，直接定位断链。
    """
    require_simulation_access(simulation_id, user, db)
    hydrate_runtime(db, run := db.get(SimulationRun, simulation_id))
    runtime = (run.config or {}).get("runtime_snapshot", {})
    m = run.metrics or {}
    tasks = runtime.get("tasks", [])
    orders = runtime.get("orders", [])
    cargos = runtime.get("cargos", [])
    robots = runtime.get("robots", [])
    arms = runtime.get("workcells", {}).get("arms", {})
    workcells = runtime.get("workcells", {}).get("workcells", {})
    events = runtime.get("sim_events", [])
    event_msgs = [str(e.get("message", "")) for e in events]
    em = " ".join(event_msgs)

    def has(needle: str) -> bool:
        return needle.lower() in em.lower()

    released = [o for o in orders if o.get("status") != "CREATED"]
    completed = [o for o in orders if o["status"] == "COMPLETED"]
    shipped_cargo = [c for c in cargos if c.get("status") == "shipped"]
    on_agv = [c for c in cargos if c.get("holder_type") == "AGV"]
    on_conveyor = [c for c in cargos if c.get("holder_type") == "CONVEYOR"]
    orphaned = [c for c in cargos if not c.get("holder_id") and c.get("status") != "shipped"]
    waiting = [r for r in robots if r.get("state") in {"waiting_workcell", "waiting_unload", "waiting_load"}]
    docked_events = has("进入") and has("Dock")
    action_created = has("ROBOT_UNLOAD_STARTED") or has("ROBOT_LOAD_STARTED")
    cargo_attached = has("CARGO_ATTACHED_TO_ROBOT")
    cargo_placed = has("CARGO_PLACED_ON_CONVEYOR") or has("CARGO_PLACED_ON_AGV")
    packed = has("进入包装站") or has("到达包装站") or bool(shipped_cargo) or bool(runtime.get("buffers", {}).get("outbound", {}).get("cargo_ids"))
    shipped_evt = has("CARGO_SHIPPED")
    order_done_evt = has("已完成出库") or has("已完成")

    # 未释放订单（CREATED 且未到 release_at）不计入断链
    def check(name: str, ok: bool, detail: str, warn: bool = False) -> dict[str, Any]:
        return {
            "chain": name, "status": "WARN" if warn else ("PASS" if ok else "FAIL"),
            "detail": detail,
        }

    chain: list[dict[str, Any]] = [
        check("Order → Task", bool(tasks), f"orders={len(orders)} tasks={len(tasks)} released={len(released)}"),
        check("Task → AGV", any(t.get("assigned_robot") for t in tasks if t["status"] != "pending") or bool([t for t in tasks if t["status"] == "active"]), f"assigned/active tasks={sum(1 for t in tasks if t.get('assigned_robot'))}/{len(tasks)}"),
        check("AGV → Pickup", has("CARGO_PICKED_FROM_RACK") or any(c.get("holder_type") == "AGV" for c in cargos), f"on_agv={len(on_agv)}"),
        check("Pickup → CargoOnAGV", any(c.get("holder_type") == "AGV" for c in cargos) or shipped_cargo, f"on_agv={len(on_agv)} shipped={len(shipped_cargo)}"),
        check("AGV → WorkcellWait", has("WAIT 点") or has("WAIT 排队") or bool(waiting), f"waiting_agv={len(waiting)}", warn=True),
        check("WorkcellWait → DockReservation", has("预约") and has("Dock"), f"workcells={len(workcells)}"),
        check("DockReservation → AGVDocked", docked_events, "AGV_DOCKED 事件"),
        check("AGVDocked → RobotUnloadTask", action_created, "ROBOT_UNLOAD_STARTED / ROBOT_LOAD_STARTED"),
        check("RobotTask → RobotAction", action_created and any(a.get("completed_actions", 0) > 0 for a in arms.values()), f"arms={len(arms)} completed_actions={sum(a.get('completed_actions', 0) for a in arms.values())}"),
        check("RobotAction → Phase", any(a.get("phase") not in {"HOME", "IDLE"} or a.get("completed_actions", 0) > 0 for a in arms.values()), f"arm phases={[a.get('phase') for a in arms.values()]}"),
        check("CargoOnAGV → CargoOnRobot", cargo_attached, "CARGO_ATTACHED_TO_ROBOT"),
        check("CargoOnRobot → CargoOnConveyor", cargo_placed, "CARGO_PLACED_ON_CONVEYOR / ON_AGV"),
        check("Conveyor → Packing", packed, "PACKING 事件"),
        check("Packing → OutboundBuffer", has("Outbound Buffer") or bool(runtime.get("buffers", {}).get("outbound", {}).get("cargo_ids")) or shipped_cargo, f"outbound_buffer={len(runtime.get('buffers', {}).get('outbound', {}).get('cargo_ids', []))}"),
        check("OutboundBuffer → Shipping", shipped_evt or bool(shipped_cargo), f"shipped={len(shipped_cargo)}"),
        check("Shipping → OrderCompleted", bool(completed) or order_done_evt, f"completed={len(completed)}/{max(len(released), 1)}"),
        check("OrderCompleted → Metrics", int(m.get("orders_completed", -1)) >= 0, f"metrics.orders_completed={m.get('orders_completed')}"),
        check("Metrics → AgentMetrics", "orders_released" in m and "arm_utilization_rate" in m, f"released={m.get('orders_released')} arm_util={m.get('arm_utilization_rate')}"),
    ]

    # Entity Consistency
    entity_issues: list[str] = []
    if orphaned:
        entity_issues.append(f"CARGO_ORPHANED x{len(orphaned)}: {[c['id'] for c in orphaned[:5]]}")
    if not arms and workcells:
        entity_issues.append("workcells 存在但 arms 为空")
    if waiting and not docked_events:
        entity_issues.append(f"{len(waiting)} 台 AGV 停在 WAIT 且无 Dock 事件")

    # Metrics Consistency
    metrics_issues: list[str] = []
    shipped_units = int(m.get("shipped_units", 0))
    if len(orders) == 0 and shipped_units > 0:
        metrics_issues.append("订单=0 但吞吐>0（旧公式/legacy 计数残留）")
    if int(m.get("arm_completed_actions", 0)) == 0 and float(m.get("arm_utilization_rate", 0)) > 0:
        metrics_issues.append("RobotAction=0 但利用率>0")
    if shipped_units > 0 and int(m.get("orders_completed", 0)) == 0 and len(orders) > 0:
        metrics_issues.append("ShippedCargo>0 但 CompletedOrders=0")

    return {
        "run_id": run.id,
        "run_status": run.status,
        "simulation_time": float(runtime.get("time", 0)),
        "chain": chain,
        "entity_consistency": {"status": "FAIL" if entity_issues else "PASS", "issues": entity_issues},
        "metrics_consistency": {"status": "FAIL" if metrics_issues else "PASS", "issues": metrics_issues},
        "summary": {
            "orders": f"{len(completed)}/{len(released)}",
            "tasks": len(tasks),
            "shipped_units": shipped_units,
            "item_throughput_per_hour": m.get("item_throughput_per_hour"),
            "arm_utilization_rate": m.get("arm_utilization_rate"),
            "arm_load_count": m.get("arm_load_count"),
            "arm_unload_count": m.get("arm_unload_count"),
            "workcell_waiting": len(waiting),
        },
    }


@router.get(
    f"{PREFIX}/projects/{{project_id}}/simulation-runs/active",
    response_model=SimulationRead | None,
    tags=["simulations"],
)
def get_active_simulation_run(
    project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> SimulationRun | None:
    """获取项目当前激活 Run：运行中/暂停的优先，其次最新创建的 Run。

    Evolution / Dashboard / Report 全部读取同一个 Run（唯一事实链）。
    """
    require_project_access(project_id, user, db)
    from sqlalchemy import case as sql_case
    active = (
        db.query(SimulationRun)
        .filter(SimulationRun.project_id == project_id)
        .order_by(
            # 运行中/暂停优先于已完成/已停止
            sql_case(
                (SimulationRun.status.in_(["running", "paused"]), 0),
                else_=1,
            ),
            SimulationRun.created_at.desc(),
        )
        .first()
    )
    if active is None:
        return None
    hydrate_runtime(db, active)
    return active


@router.post(
    f"{PREFIX}/projects/{{project_id}}/simulation-runs/{{run_id}}/snapshots",
    tags=["simulations"],
)
def create_run_snapshot(
    project_id: str,
    run_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """运行中诊断快照（EvolutionSnapshot）：metrics/agentMetrics/alerts/traffic/device。

    用于 Evolution MODE 2（Running Snapshot）：基于当前快照快速分析。
    """
    require_project_access(project_id, user, db)
    run = db.get(SimulationRun, run_id)
    if run is None or run.project_id != project_id:
        raise HTTPException(status_code=404, detail="Run 不存在或不属于该项目")
    hydrate_runtime(db, run)
    runtime = (run.config or {}).get("runtime_snapshot", {})
    metrics = run.metrics or {}
    from app.services.simulation import simulation_service

    metrics = simulation_service._metrics(runtime)
    snapshot: dict[str, Any] = {
        "snapshot_id": new_id(),
        "run_id": run.id,
        "project_id": project_id,
        "simulation_time": float(runtime.get("time", 0)),
        "run_status": run.status,
        "metrics": metrics,
        "agent_metrics": {
            "warehouse": {
                "completed_orders": metrics.get("orders_completed", 0),
                "released_orders": metrics.get("orders_released", 0),
                "total_inventory": metrics.get("total_inventory", 0),
                "throughput": metrics.get("item_throughput_per_hour", 0),
            },
            "operation": {
                "arm_utilization": metrics.get("arm_utilization_rate", 0),
                "load_count": metrics.get("arm_load_count", 0),
                "unload_count": metrics.get("arm_unload_count", 0),
            },
            "dispatch": {
                "active_tasks": metrics.get("active_tasks", 0),
                "completion_rate": metrics.get("completion_rate", 0),
            },
            "navigation": {
                "congestion": metrics.get("congestion_count", 0),
                "collision_avoided": metrics.get("collision_avoided", 0),
            },
            "energy": {
                "avg_battery": metrics.get("avg_battery", 0),
                "charging": metrics.get("charging_count", 0),
            },
            "safety": {
                "deadlock": metrics.get("deadlock_count", 0),
                "emergency_stop": metrics.get("traffic", {}).get("collision_prevented", 0),
            },
        },
        "alerts": [
            {"category": e.get("category"), "message": e.get("message"), "time": e.get("time")}
            for e in (runtime.get("sim_events") or [])[-20:]
        ],
        "traffic_stats": metrics.get("traffic", {}),
        "device_stats": {
            "agv": {
                "total": metrics.get("agv_total_count", 0),
                "busy": metrics.get("agv_busy_count", 0),
                "utilization": metrics.get("agv_utilization", 0),
            },
            "robot": {
                "total": metrics.get("arm_total_count", 0),
                "busy": metrics.get("arm_busy_count", 0),
                "utilization": metrics.get("arm_utilization_rate", 0),
            },
        },
        "created_at": datetime.now(UTC).isoformat(),
    }
    record_audit(db, user, "simulation.create_snapshot", "simulation", run.id, {"simulation_time": snapshot["simulation_time"]})
    db.commit()
    return snapshot
