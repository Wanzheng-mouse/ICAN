"""Authenticated orchestration views derived from the active project and simulation runtime."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.domain import (
    User,
    get_current_user,
    record_audit,
    require_project_access,
    require_simulation_access,
)
from app.models import (
    AuditLog,
    GenerationJob,
    ProjectFile,
    SimulationRun,
    SimulationRuntimeState,
    SimulationTaskRecord,
    StrategyVersion,
)
from app.shared import PREFIX, _utcnow

router = APIRouter()

_AGENT_DEFINITIONS = [
    ("dispatch", "规划决策体", "任务拆解、优先级排序与全局派发"),
    ("navigation", "路径规划体", "A* 路径规划、时间窗预约与避碰"),
    ("operation", "作业协同体", "AGV、输送线、工位与机械臂联动"),
    ("energy", "能源管理体", "电量预测、充电阈值与低电调度"),
    ("safety", "安全监控体", "冲突、死锁、超时与异常恢复"),
    ("evaluation", "评估优化体", "吞吐、等待、拥堵与能耗诊断"),
    ("report", "报告生成体", "运行快照、决策证据与审计整理"),
]

# 2-row serpentine layout (fits cleanly inside the center column at readable zoom)
_FLOW_DEFINITIONS = [
    ("understand", "需求理解", "解析业务目标、规模与约束", "dispatch", 20, 44),
    ("plan", "任务规划", "拆解订单、货物与设备任务链", "dispatch", 250, 44),
    ("schedule", "资源调度", "分配 AGV、机械臂与工位", "operation", 480, 44),
    ("navigate", "路径规划", "生成带预约与避碰的通行计划", "navigation", 710, 44),
    ("execute", "协同执行", "驱动设备、货物与输送线状态", "operation", 710, 210),
    ("evaluate", "运行评估", "计算吞吐、等待、拥堵与能耗", "evaluation", 480, 210),
    ("report", "结果输出", "沉淀快照、事件与审计证据", "report", 250, 210),
]

_STRATEGY_ALLOWED_KEYS = {
    "speed",
    "distance_weight",
    "battery_weight",
    "charge_threshold",
    "agv_distance_weight",
    "agv_battery_weight",
    "agv_waiting_weight",
    "workcell_queue_weight",
    "workcell_distance_weight",
    "queue_timeout",
    "congestion_factor",
    "retry_count",
    "timeout_seconds",
}

_TASK_ALLOCATION_OPTIONS = [
    "负载与距离加权",
    "最短路径优先",
    "低电量均衡优先",
    "工位队列均衡",
]

_PRIORITY_RULE_OPTIONS = [
    "订单优先级 + 截止时间",
    "先到先服务 (FIFO)",
    "出库履约优先",
    "异常重试抢占",
]


def _format_size(num_bytes: int) -> str:
    size = float(max(0, num_bytes or 0))
    if size < 1024:
        return f"{int(size)} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"


def _runtime_context(
    simulation_id: str | None,
    user: User,
    db: Session,
) -> tuple[SimulationRun | None, list[SimulationTaskRecord], dict[str, Any]]:
    if not simulation_id:
        return None, [], {}
    run = require_simulation_access(simulation_id, user, db)
    tasks = (
        db.query(SimulationTaskRecord)
        .filter(SimulationTaskRecord.simulation_id == simulation_id)
        .order_by(SimulationTaskRecord.updated_at.desc())
        .all()
    )
    state = db.get(SimulationRuntimeState, simulation_id)
    runtime = state.runtime if state is not None and isinstance(state.runtime, dict) else {}
    return run, tasks, runtime


def _task_status(value: str) -> str:
    normalized = (value or "").lower()
    if normalized in {"active", "running", "in_progress", "loading", "unloading", "moving"}:
        return "running"
    if normalized in {"completed", "done", "finished"}:
        return "completed"
    if normalized in {"blocked", "failed", "fault", "abnormal", "error"}:
        return "abnormal"
    return "pending"


def _extract_strategy_dict(run: SimulationRun | None, runtime: dict[str, Any]) -> dict[str, Any]:
    config = (run.config or {}) if run is not None else {}
    live = runtime.get("_strategy") if isinstance(runtime.get("_strategy"), dict) else {}
    return {
        "taskAllocation": str(config.get("task_allocation") or live.get("task_allocation") or "负载与距离加权"),
        "priorityRule": str(config.get("priority_rule") or live.get("priority_rule") or "订单优先级 + 截止时间"),
        "congestionFactor": round(float(config.get("congestion_factor", live.get("congestion_factor", 0.65))), 2),
        "retryCount": int(config.get("retry_count", live.get("retry_count", 3))),
        "chargeThreshold": int(config.get("charge_threshold", live.get("charge_threshold", 20))),
        "timeoutSec": int(config.get("timeout_seconds", live.get("timeout_seconds", 30))),
    }


def _count_branch_events(run: SimulationRun | None, runtime: dict[str, Any], tasks: list[SimulationTaskRecord]) -> dict[str, int]:
    events: list[dict[str, Any]] = []
    if isinstance(runtime.get("sim_events"), list):
        events.extend(e for e in runtime["sim_events"] if isinstance(e, dict))
    if run is not None and isinstance(run.events, list):
        events.extend(e for e in run.events if isinstance(e, dict))

    conflict_count = 0
    fault_count = sum(1 for t in tasks if _task_status(t.status) == "abnormal")
    charge_count = 0

    robots = runtime.get("robots") if isinstance(runtime.get("robots"), list) else []
    for r in robots:
        if isinstance(r, dict) and str(r.get("state", "")).lower() == "charging":
            charge_count += 1

    for ev in events:
        text = f"{ev.get('category', '')} {ev.get('type', '')} {ev.get('message', '')} {ev.get('description', '')}".lower()
        if any(k in text for k in ("冲突", "避碰", "死锁", "congestion", "conflict", "replan", "拥堵")):
            conflict_count += 1
        elif any(k in text for k in ("故障", "fault", "error", "异常注入", "anomaly")):
            fault_count += 1
        elif any(k in text for k in ("充电", "低电", "charge")):
            charge_count += 1

    return {
        "conflict": conflict_count,
        "fault": fault_count,
        "charge": charge_count,
    }


@router.get(f"{PREFIX}/orchestration/agents", tags=["orchestration"])
def list_orchestration_agents(
    simulation_id: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    run, tasks, runtime = _runtime_context(simulation_id, user, db)
    active = sum(1 for task in tasks if _task_status(task.status) == "running")
    completed = sum(1 for task in tasks if _task_status(task.status) == "completed")
    failed = sum(1 for task in tasks if _task_status(task.status) == "abnormal")
    pending = sum(1 for task in tasks if _task_status(task.status) == "pending")
    total_tasks = len(tasks)
    denom = max(1, total_tasks)

    robots = [r for r in (runtime.get("robots") or []) if isinstance(r, dict)]
    robot_count = len(robots)
    idle_robot_states = {"idle", "paused", "standby", "charging", "error", "fault", ""}
    busy_robots = sum(1 for r in robots if str(r.get("state", "")).lower() not in idle_robot_states)
    charging_robots = sum(1 for r in robots if str(r.get("state", "")).lower() == "charging")
    avg_battery = round(sum(float(r.get("battery", 100) or 0) for r in robots) / robot_count, 1) if robot_count else 0.0
    low_battery_count = sum(1 for r in robots if float(r.get("battery", 100) or 0) < 25)
    raw_arms = runtime.get("arms")
    if isinstance(raw_arms, list) and raw_arms:
        arms = [a for a in raw_arms if isinstance(a, dict)]
    else:
        wc_arms = (runtime.get("workcells") or {}).get("arms") if isinstance(runtime.get("workcells"), dict) else {}
        arms = [a for a in (wc_arms.values() if isinstance(wc_arms, dict) else []) if isinstance(a, dict)]
    busy_arms = sum(1 for a in arms if str(a.get("state", "")).lower() not in {"idle", "home", "standby", ""})

    sim_time = float(runtime.get("time", 0) or 0)
    running = run is not None and run.status == "running"
    finished = run is not None and run.status in {"finished", "completed"}
    events = [e for e in (runtime.get("sim_events") or []) if isinstance(e, dict)]

    # Build role-specific realistic loads and details
    agents: list[dict[str, Any]] = []
    for role, name, responsibility in _AGENT_DEFINITIONS:
        if run is None:
            load = 0
            latency = 0
            status = "paused"
            success_rate = 100.0
            details: list[dict[str, Any]] = [
                {"label": "职责", "value": responsibility},
                {"label": "关联任务", "value": 0},
            ]
        else:
            if role == "dispatch":
                load = min(100, round(((active + pending * 0.4) / denom) * 90)) if total_tasks else (15 if running else 0)
                latency = 18 + min(65, active * 3 + pending)
                details = [
                    {"label": "职责", "value": responsibility},
                    {"label": "待派发/进行中", "value": f"{pending} / {active}"},
                    {"label": "总任务数", "value": total_tasks},
                ]
            elif role == "navigation":
                load = min(100, round((busy_robots / max(1, robot_count)) * 100)) if robot_count else 0
                latency = 24 + min(90, busy_robots * 6)
                details = [
                    {"label": "职责", "value": responsibility},
                    {"label": "运行中 AGV", "value": f"{busy_robots} / {robot_count}"},
                    {"label": "导航事件", "value": sum(1 for e in events if "避" in str(e.get("message", "")) or "路径" in str(e.get("message", "")))},
                ]
            elif role == "operation":
                arm_ratio = (busy_arms / max(1, len(arms))) if arms else 0
                robot_ratio = (busy_robots / max(1, robot_count)) if robot_count else 0
                load = min(100, round((arm_ratio * 0.45 + robot_ratio * 0.55) * 100))
                latency = 22 + min(80, (busy_arms + busy_robots) * 4)
                details = [
                    {"label": "职责", "value": responsibility},
                    {"label": "活跃机械臂", "value": f"{busy_arms} / {len(arms)}"},
                    {"label": "执行中任务", "value": active},
                ]
            elif role == "energy":
                load = min(100, round((charging_robots / max(1, robot_count)) * 60 + low_battery_count * 15)) if robot_count else 0
                latency = 14 + charging_robots * 5 + low_battery_count * 3
                details = [
                    {"label": "职责", "value": responsibility},
                    {"label": "平均电量", "value": f"{avg_battery}%"},
                    {"label": "充电/低电", "value": f"{charging_robots} / {low_battery_count}"},
                ]
            elif role == "safety":
                load = min(100, round(failed * 28 + (18 if running else 0)))
                latency = 12 + failed * 12
                details = [
                    {"label": "职责", "value": responsibility},
                    {"label": "异常任务", "value": failed},
                    {"label": "告警事件", "value": sum(1 for e in (run.events or []) if isinstance(e, dict) and e.get("severity") in {"warning", "error", "critical"})},
                ]
            elif role == "evaluation":
                progress_ratio = completed / denom
                load = min(100, round(progress_ratio * 70 + (22 if running else 0))) if total_tasks or finished else 0
                latency = 36 + min(80, total_tasks // 2)
                details = [
                    {"label": "职责", "value": responsibility},
                    {"label": "已完成任务", "value": f"{completed} / {total_tasks}"},
                    {"label": "仿真时钟", "value": f"{round(sim_time, 1)}s"},
                ]
            else:  # report
                load = min(100, round(min(1.0, len(events) / 60.0) * 85)) if events else (10 if finished else 0)
                latency = 28 + min(60, len(events) // 3)
                details = [
                    {"label": "职责", "value": responsibility},
                    {"label": "已采集事件", "value": len(events)},
                    {"label": "运行状态", "value": run.status},
                ]

            if role == "safety" and failed > 0:
                status = "fault"
            elif running:
                status = "running"
            elif finished:
                status = "running" if role in {"evaluation", "report"} else "paused"
            else:
                status = "paused"

            success_rate = max(0.0, round(100.0 - (failed / denom) * 100.0, 1)) if total_tasks else 100.0

        # Generate a smooth deterministic 6-point trend around actual load
        spark = [
            max(0, min(100, round(load * 0.65))),
            max(0, min(100, round(load * 0.78))),
            max(0, min(100, round(load * 0.92))),
            max(0, min(100, round(load * 0.86))),
            max(0, min(100, round(load * 0.96))),
            load,
        ] if load > 0 else [0, 0, 0, 0, 0, 0]

        agents.append(
            {
                "id": f"agent-{role}",
                "name": name,
                "role": role,
                "status": status,
                "load": load,
                "latency": latency,
                "successRate": success_rate,
                "isPrimary": role == "dispatch",
                "details": details,
                "sparkline": spark,
            }
        )
    return agents


@router.get(f"{PREFIX}/orchestration/queue", tags=["orchestration"])
def list_orchestration_queue(
    simulation_id: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    _, tasks, _ = _runtime_context(simulation_id, user, db)
    result: list[dict[str, Any]] = []
    for task in tasks:
        payload = task.payload or {}
        raw_progress = float(payload.get("progress", 0) or 0)
        progress = raw_progress * 100 if 0 < raw_progress <= 1 else raw_progress
        if _task_status(task.status) == "completed" and progress == 0:
            progress = 100.0
        raw_prio = payload.get("priority", "normal")
        if isinstance(raw_prio, (int, float)):
            prio = "high" if raw_prio <= 2 else "low" if raw_prio >= 4 else "normal"
        else:
            prio = raw_prio if raw_prio in {"high", "normal", "low"} else "normal"

        raw_type = str(payload.get("type") or payload.get("kind") or "move").lower()
        if raw_type in {"pick", "pickup", "outbound"}:
            t_type = "pick"
        elif raw_type in {"pack", "putaway", "receive", "inbound"}:
            t_type = "pack"
        elif raw_type in {"charge", "charging"}:
            t_type = "charge"
        else:
            t_type = "move"

        result.append(
            {
                "id": task.task_id,
                "type": t_type,
                "fromStationId": payload.get("from_station_id") or payload.get("source") or payload.get("from"),
                "toStationId": payload.get("to_station_id") or payload.get("destination") or payload.get("to"),
                "status": _task_status(task.status),
                "assignedRobotId": task.assigned_robot or "—",
                "priority": prio,
                "progress": round(min(100, max(0, progress)), 1),
                "eta": str(payload.get("eta", "—")),
                "createdAt": task.updated_at.isoformat(),
            }
        )
    return result


@router.get(f"{PREFIX}/orchestration/flow-nodes", tags=["orchestration"])
def list_orchestration_flow_nodes(
    simulation_id: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    run, tasks, _ = _runtime_context(simulation_id, user, db)
    completed = sum(1 for task in tasks if _task_status(task.status) == "completed")
    abnormal = sum(1 for task in tasks if _task_status(task.status) == "abnormal")
    active = sum(1 for task in tasks if _task_status(task.status) == "running")
    total = max(1, len(tasks))
    ratio = completed / total

    nodes = []
    for index, (node_id, label, description, agent_role, x, y) in enumerate(_FLOW_DEFINITIONS, start=1):
        if run is None:
            status = "pending"
        elif run.status in {"finished", "completed"}:
            status = "completed"
        elif node_id in {"understand", "plan"}:
            status = "completed"
        elif node_id == "schedule":
            status = "completed" if active or completed else ("running" if run.status == "running" else "pending")
        elif node_id == "navigate":
            status = "abnormal" if abnormal and active == 0 else ("running" if run.status == "running" and active else ("completed" if completed else "pending"))
        elif node_id == "execute":
            status = "abnormal" if abnormal > 0 else ("running" if run.status == "running" and active else ("completed" if ratio >= 0.99 else "pending"))
        elif node_id == "evaluate":
            status = "monitoring" if run.status == "running" and completed > 0 else ("completed" if ratio >= 0.99 else "pending")
        else:  # report
            status = "monitoring" if run.status == "running" and ratio >= 0.5 else ("completed" if ratio >= 0.99 else "pending")

        nodes.append(
            {
                "id": node_id,
                "label": label,
                "index": index,
                "status": status,
                "x": x,
                "y": y,
                "description": description,
                "agentRole": agent_role,
            }
        )
    return nodes


@router.get(f"{PREFIX}/orchestration/flow-edges", tags=["orchestration"])
def list_orchestration_flow_edges(
    user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    del user
    return [
        {"from": _FLOW_DEFINITIONS[index][0], "to": _FLOW_DEFINITIONS[index + 1][0]}
        for index in range(len(_FLOW_DEFINITIONS) - 1)
    ]


@router.get(f"{PREFIX}/orchestration/strategy", tags=["orchestration"])
def get_orchestration_strategy(
    simulation_id: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    run, _, runtime = _runtime_context(simulation_id, user, db)
    data = _extract_strategy_dict(run, runtime)
    data["allocationOptions"] = _TASK_ALLOCATION_OPTIONS
    data["priorityRuleOptions"] = _PRIORITY_RULE_OPTIONS
    return data


@router.put(f"{PREFIX}/orchestration/strategy", tags=["orchestration"])
def update_orchestration_strategy(
    payload: dict[str, Any] = Body(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    simulation_id = payload.get("simulation_id")
    if not simulation_id:
        raise HTTPException(status_code=400, detail="请先选择需要配置策略的仿真运行")
    run = require_simulation_access(str(simulation_id), user, db, write=True)

    from app.services.runtime_scheduler import hydrate_runtime, persist_runtime

    hydrate_runtime(db, run)
    config = dict(run.config or {})
    runtime = dict(config.get("runtime_snapshot") or {})
    live_strategy = dict(runtime.get("_strategy") or {})

    updated_fields: list[str] = []
    field_map = {
        "taskAllocation": ("task_allocation", str),
        "priorityRule": ("priority_rule", str),
        "congestionFactor": ("congestion_factor", float),
        "retryCount": ("retry_count", int),
        "chargeThreshold": ("charge_threshold", int),
        "timeoutSec": ("timeout_seconds", int),
    }

    for camel, (snake, caster) in field_map.items():
        if camel in payload and payload[camel] is not None:
            val = caster(payload[camel])
            if camel == "congestionFactor":
                val = max(0.0, min(2.0, round(val, 2)))
            elif camel == "retryCount":
                val = max(0, min(10, val))
            elif camel == "chargeThreshold":
                val = max(5, min(80, val))
            elif camel == "timeoutSec":
                val = max(5, min(300, val))
            config[snake] = val
            live_strategy[snake] = val
            updated_fields.append(snake)

    runtime["_strategy"] = live_strategy
    if updated_fields:
        runtime.setdefault("sim_events", []).append(
            {
                "time": round(float(runtime.get("time", 0) or 0), 1),
                "category": "SYSTEM",
                "message": f"编排策略更新：{', '.join(updated_fields)}",
            }
        )
    config["runtime_snapshot"] = runtime
    run.config = config
    persist_runtime(db, run)

    record_audit(
        db,
        user,
        "orchestration.strategy.update",
        "orchestration",
        str(simulation_id),
        {k: payload.get(k) for k in field_map if k in payload},
    )
    db.commit()

    result = _extract_strategy_dict(run, runtime)
    result["allocationOptions"] = _TASK_ALLOCATION_OPTIONS
    result["priorityRuleOptions"] = _PRIORITY_RULE_OPTIONS
    return result


@router.get(f"{PREFIX}/orchestration/goal", tags=["orchestration"])
def get_orchestration_goal(
    project_id: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if not project_id:
        return {
            "userRequirement": "请选择项目后查看其业务目标与约束。",
            "parsedResult": {
                "coreGoal": "在安全约束下提升订单履约效率",
                "constraints": ["路径无碰撞", "任务状态可追踪", "低电量自动充电"],
                "priority": "normal",
                "expectedFinish": "待绑定仿真运行",
            },
            "uploadedFiles": [],
        }

    project = require_project_access(project_id, user, db)
    requirement = (project.requirement or "").strip()

    # Load real non-deleted project files
    files = (
        db.query(ProjectFile)
        .filter(ProjectFile.project_id == project_id, ProjectFile.deleted_at.is_(None))
        .order_by(ProjectFile.created_at.desc())
        .limit(12)
        .all()
    )
    uploaded_files = [
        {"name": f.filename, "size": _format_size(int(f.size or 0))}
        for f in files
    ]

    # Try enriching parsed goal from the latest GenerationJob for this project
    latest_job = (
        db.query(GenerationJob)
        .filter(GenerationJob.project_id == project_id)
        .order_by(GenerationJob.created_at.desc())
        .first()
    )
    analysis = latest_job.analysis if latest_job and isinstance(latest_job.analysis, dict) else {}
    constraints = []
    if isinstance(analysis.get("constraints"), list):
        constraints = [str(c) for c in analysis["constraints"][:6] if c]
    if not constraints:
        constraints = ["路径无碰撞与路权预约", "任务状态全链路可追踪", "低电量自动回充调度"]
        if any(k in requirement for k in ("冷链", "低温", "-18")):
            constraints.append("温区隔离与冷链时效约束")
        if any(k in requirement for k in ("医药", "GSP", "合规")):
            constraints.append("GSP 追溯与审计留痕")
        if any(k in requirement for k in ("高峰", "大促", "吞吐")):
            constraints.append("波峰订单防拥堵分流")

    core_goal = str(analysis.get("core_goal") or analysis.get("summary") or "").strip()
    if not core_goal:
        core_goal = (requirement[:68] + "...") if len(requirement) > 68 else (requirement or "在安全约束下提升订单履约效率")

    expected = str(analysis.get("expected_finish") or "由当前订单规模与运行速度动态估算")
    if latest_job and latest_job.requirement and not requirement:
        requirement = latest_job.requirement

    return {
        "userRequirement": requirement or "当前项目暂无自然语言需求描述，可在首页「一言造场」补充。",
        "parsedResult": {
            "coreGoal": core_goal,
            "constraints": constraints,
            "priority": "high" if any(k in requirement for k in ("高峰", "紧急", "医药", "冷链")) else "normal",
            "expectedFinish": expected,
        },
        "uploadedFiles": uploaded_files,
    }


@router.get(f"{PREFIX}/orchestration/branches", tags=["orchestration"])
def list_orchestration_branches(
    simulation_id: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    run, tasks, runtime = _runtime_context(simulation_id, user, db)
    counts = _count_branch_events(run, runtime, tasks)
    return [
        {
            "key": "conflict",
            "title": "道路冲突：重新规划并等待路权",
            "triggerCount": counts["conflict"],
        },
        {
            "key": "fault",
            "title": "设备故障：释放任务并重新分配",
            "triggerCount": counts["fault"],
        },
        {
            "key": "charge",
            "title": "低电量：插入充电任务后恢复作业",
            "triggerCount": counts["charge"],
        },
    ]


@router.get(f"{PREFIX}/orchestration/robots", tags=["orchestration"])
def list_orchestration_robots(
    simulation_id: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    _, _, runtime = _runtime_context(simulation_id, user, db)
    robots = [r for r in (runtime.get("robots") or []) if isinstance(r, dict)]
    result = []
    for r in robots:
        result.append(
            {
                "id": str(r.get("id", "")),
                "name": str(r.get("name") or r.get("id") or "AGV"),
                "state": str(r.get("state") or "idle"),
                "battery": round(float(r.get("battery", 100) or 0), 1),
                "currentTaskId": r.get("task_id") or r.get("current_task_id"),
                "type": str(r.get("type") or r.get("kind") or "agv"),
            }
        )
    return result


@router.get(f"{PREFIX}/orchestration/events", tags=["orchestration"])
def list_orchestration_events(
    simulation_id: str | None = None,
    project_id: str | None = None,
    limit: int = 30,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    cap = max(5, min(100, int(limit or 30)))
    items: list[dict[str, Any]] = []

    if simulation_id:
        run, _, runtime = _runtime_context(simulation_id, user, db)
        for ev in (runtime.get("sim_events") or [])[-cap:]:
            if isinstance(ev, dict):
                items.append(
                    {
                        "source": "runtime",
                        "category": str(ev.get("category") or "SYSTEM"),
                        "timeLabel": f"T+{float(ev.get('time', 0) or 0):.1f}s",
                        "message": str(ev.get("message") or ""),
                    }
                )
        if run is not None and isinstance(run.events, list):
            for ev in run.events[-15:]:
                if isinstance(ev, dict):
                    items.append(
                        {
                            "source": "run",
                            "category": str(ev.get("type") or "EVENT").upper(),
                            "timeLabel": str(ev.get("severity") or "info"),
                            "message": str(ev.get("description") or ev.get("message") or ""),
                        }
                    )

    target_id = str(simulation_id or project_id or "")
    audits = (
        db.query(AuditLog)
        .filter(AuditLog.resource_type == "orchestration")
        .filter(AuditLog.resource_id == target_id if target_id else AuditLog.user_id == user.id)
        .order_by(AuditLog.created_at.desc())
        .limit(12)
        .all()
    )
    for log in audits:
        detail = log.detail if isinstance(log.detail, dict) else {}
        action_label = str(detail.get("action") or log.action)
        items.append(
            {
                "source": "audit",
                "category": "AUDIT",
                "timeLabel": log.created_at.strftime("%H:%M:%S"),
                "message": f"编排指令：{action_label}",
            }
        )

    # Reverse runtime/run items so newest appear first
    return list(reversed(items[-cap:])) if len(items) > cap else list(reversed(items))


@router.post(f"{PREFIX}/orchestration/execute", tags=["orchestration"])
def execute_orchestration(
    payload: dict[str, Any] | None = Body(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    command = payload or {}
    if command.get("project_id"):
        require_project_access(str(command["project_id"]), user, db, write=True)
    if command.get("simulation_id"):
        require_simulation_access(str(command["simulation_id"]), user, db, write=True)

    action = str(command.get("action", "dispatch"))
    simulation_id = command.get("simulation_id")
    decisions: list[dict[str, Any]] = []
    runtime_params: dict[str, Any] = {}
    applied_strategy: dict[str, Any] = {}
    runtime_params_updated = False
    error_message: str | None = None

    if simulation_id:
        run = db.get(SimulationRun, str(simulation_id))
        if run is not None:
            try:
                runtime_params_updated = _execute_orchestration_action(
                    db,
                    run,
                    command,
                    action,
                    decisions,
                    runtime_params,
                    applied_strategy,
                )
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                error_message = f"{type(exc).__name__}: {str(exc)[:200]}"
                decisions.append(
                    {
                        "action": action,
                        "target": str(simulation_id),
                        "reason": f"执行失败：{error_message}",
                        "impact": [],
                    }
                )

    audit_target = str(simulation_id or command.get("project_id") or user.id)
    record_audit(db, user, "orchestration.execute", "orchestration", audit_target, {"action": action, **command})
    db.commit()

    return {
        "status": "error" if error_message else ("executed" if decisions else "started"),
        "started_at": _utcnow().isoformat(),
        "command": command,
        "executed": bool(decisions) and error_message is None,
        "error": error_message,
        "decisions": decisions,
        "runtime_params_updated": runtime_params_updated,
        "strategy_applied": applied_strategy or None,
    }


def _execute_orchestration_action(
    db: Session,
    run: SimulationRun,
    command: dict[str, Any],
    action: str,
    decisions: list[dict[str, Any]],
    runtime_params: dict[str, Any],
    applied_strategy: dict[str, Any],
) -> bool:
    """Apply orchestration command to the active simulation runtime and log decisions."""
    from app.services.runtime_scheduler import hydrate_runtime, persist_runtime

    hydrate_runtime(db, run)
    config = dict(run.config or {})
    runtime = dict(config.get("runtime_snapshot") or {})
    runtime_params_updated = False

    if action == "apply_strategy" and command.get("strategy_id"):
        version = db.get(StrategyVersion, str(command["strategy_id"]))
        if version is not None:
            applied_strategy.update({"version": version.version, "name": version.name, "id": version.id})
            params = dict(version.parameters or {})
            runtime["_strategy"] = {**(runtime.get("_strategy") or {}), **params}
            for k in ("congestion_factor", "retry_count", "charge_threshold", "timeout_seconds"):
                if k in params:
                    config[k] = params[k]
            for old in (
                db.query(StrategyVersion)
                .filter(StrategyVersion.project_id == version.project_id, StrategyVersion.status == "ACTIVE")
                .all()
            ):
                old.status = "VALIDATED"
            version.status = "ACTIVE"
            version.activated_at = _utcnow()
            runtime_params_updated = True
            decisions.append(
                {
                    "action": "apply_strategy",
                    "target": version.id,
                    "reason": f"策略 V{version.version}（{version.name}）已激活并注入运行参数",
                    "impact": list(params.keys())[:8],
                }
            )
    elif action in {"dispatch", "tune"}:
        # Accept either command.parameters or command.strategy (camelCase / snake_case)
        raw_params = command.get("parameters") or command.get("strategy") or {}
        if isinstance(raw_params, dict):
            alias_map = {
                "congestionFactor": "congestion_factor",
                "retryCount": "retry_count",
                "chargeThreshold": "charge_threshold",
                "timeoutSec": "timeout_seconds",
                "taskAllocation": "task_allocation",
                "priorityRule": "priority_rule",
            }
            normalized: dict[str, Any] = {}
            for k, v in raw_params.items():
                if v is None:
                    continue
                target_key = alias_map.get(k, k)
                if target_key in {"task_allocation", "priority_rule"}:
                    config[target_key] = str(v)
                    normalized[target_key] = str(v)
                elif target_key in _STRATEGY_ALLOWED_KEYS:
                    num = float(v)
                    normalized[target_key] = num
                    config[target_key] = int(num) if target_key in {"retry_count", "charge_threshold", "timeout_seconds"} else num

            if normalized:
                current = dict(runtime.get("_strategy") or {})
                runtime_params.update({**current, **normalized})
                runtime["_strategy"] = dict(runtime_params)
                runtime_params_updated = True
                decisions.append(
                    {
                        "action": action,
                        "target": "runtime._strategy",
                        "reason": "调度器策略参数已同步并注入仿真",
                        "impact": list(normalized.keys()),
                    }
                )
    elif action == "replan":
        # Reset stuck/abnormal tasks back to pending for immediate re-dispatch
        tasks_list = runtime.get("tasks") if isinstance(runtime.get("tasks"), list) else []
        requeued: list[str] = []
        for task in tasks_list:
            if isinstance(task, dict) and _task_status(str(task.get("status", ""))) == "abnormal":
                task["status"] = "pending"
                task["assigned_robot"] = None
                requeued.append(str(task.get("id", "")))
        for rec in (
            db.query(SimulationTaskRecord)
            .filter(SimulationTaskRecord.simulation_id == run.id)
            .all()
        ):
            if _task_status(rec.status) == "abnormal":
                rec.status = "pending"
                rec.assigned_robot = None
        decisions.append(
            {
                "action": "replan",
                "target": run.id,
                "reason": f"已重排 {len(requeued)} 个异常任务进入待派发队列" if requeued else "当前无异常阻塞任务，已完成队列健康复核",
                "impact": requeued[:8] or ["queue_checked"],
            }
        )
    elif action == "charge" and command.get("robot_id"):
        robot_id = str(command["robot_id"])
        for robot in runtime.get("robots", []):
            if isinstance(robot, dict) and robot.get("id") == robot_id:
                robot["battery"] = min(float(robot.get("battery", 20) or 20), 15.0)
                robot["state"] = "charging"
                robot["remaining"] = 18.0
                decisions.append(
                    {
                        "action": "charge",
                        "target": robot_id,
                        "reason": f"已向 {robot_id} 下发强制充电调度指令",
                        "impact": ["battery", "state"],
                    }
                )
                break

    if decisions:
        impact_text = "；".join(str(d.get("reason", "")) for d in decisions)
        runtime.setdefault("sim_events", []).append(
            {
                "time": round(float(runtime.get("time", 0) or 0), 1),
                "category": "SYSTEM",
                "message": f"编排执行 [{action}]：{impact_text}"[:220],
            }
        )
        config["runtime_snapshot"] = runtime
        run.config = config
        run.events = [
            *(run.events or [])[-99:],
            {
                "type": "orchestration",
                "severity": "info",
                "description": f"编排执行 {action}：{impact_text}"[:180],
            },
        ]
        persist_runtime(db, run)

    return runtime_params_updated
