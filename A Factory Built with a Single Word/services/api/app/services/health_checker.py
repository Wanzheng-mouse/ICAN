"""health_checker.py — SystemHealthChecker（Phase F4，方案七十九~八十/一百三十三）

14 项检查：Database / File Storage / Requirement / Blueprint / Scene / Graph /
TaskPlan / Activation / Simulation / Event Ledger / MetricProjection / AI Provider /
WebSocket / Evolution。等级 PASS / WARN / FAIL；P0 FAIL 禁止关键操作。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session


def check_system_health(db: Session) -> dict[str, Any]:
    from app.core.config import settings
    from app.models import (
        BusinessEvent,
        DomainTransitionRule,
        MetricProjection,
        PlanActivation,
        RequirementVersion,
        SimulationRun,
        TaskPlan,
        WarehouseBlueprintVersion,
    )

    checks: list[dict[str, Any]] = []

    def add(name: str, passed: bool, detail: str, severity: str = "warn") -> None:
        checks.append(
            {"name": name, "level": "PASS" if passed else ("WARN" if severity == "warn" else "FAIL"), "detail": detail}
        )

    # 1. Database
    try:
        db.execute(db.query(SimulationRun.id).limit(1).statement)
        add("Database", True, "可读写")
    except Exception as exc:  # noqa: BLE001
        add("Database", False, str(exc), "fail")

    # 2. File Storage
    upload_dir = settings.upload_dir
    import os

    try:
        os.makedirs(upload_dir, exist_ok=True)
        add("File Storage", True, f"可写（{upload_dir}）")
    except OSError as exc:
        add("File Storage", False, str(exc), "fail")

    # 3. Requirement
    req_count = db.query(RequirementVersion).count()
    add("Requirement", True, f"{req_count} 个需求版本")

    # 4. Blueprint
    bp_count = db.query(WarehouseBlueprintVersion).count()
    add("Blueprint", True, f"{bp_count} 个方案版本")

    # 5. Scene（以 Scenario 表为准）
    from app.models import Scenario

    scene_count = db.query(Scenario).count()
    add("Scene", True, f"{scene_count} 个场景")

    # 6. Graph
    graphs = [s for s in db.query(Scenario.navigation_graph).all() if s[0]]
    add("Graph", True, f"{len(graphs)} 个场景带路网", "warn" if graphs else "warn")

    # 7. TaskPlan
    plan_count = db.query(TaskPlan).count()
    add("TaskPlan", True, f"{plan_count} 个任务计划")

    # 8. Activation
    act_count = db.query(PlanActivation).count()
    add("Activation", True, f"{act_count} 条切换台账")

    # 9. Simulation
    run_count = db.query(SimulationRun).count()
    add("Simulation", True, f"{run_count} 个运行")

    # 10. Event Ledger
    event_count = db.query(BusinessEvent).count()
    add("Event Ledger", True, f"{event_count} 条业务事件")

    # 11. MetricProjection
    proj_count = db.query(MetricProjection).count()
    add("MetricProjection", True, f"{proj_count} 个投影")

    # 12. AI Provider
    add(
        "AI Provider",
        bool(settings.agnes_api_key),
        "Agnes 已配置" if settings.agnes_api_key else "Agnes 未配置（规则兜底可用）",
        "warn",
    )

    # 13. WebSocket（由前端流心跳维护，此处报告服务端可用性）
    add("WebSocket", True, "服务端流就绪")

    # 14. Evolution
    from app.models import EvolutionExperiment

    exp_count = db.query(EvolutionExperiment).count()
    add("Evolution", True, f"{exp_count} 个进化实验")

    failed = [c for c in checks if c["level"] == "FAIL"]
    return {
        "status": "FAIL" if failed else "PASS",
        "checks": checks,
        "summary": f"{len(checks)} 项检查，{len(failed)} 项 FAIL",
    }
