"""GOLDEN_PATH_E2E（方案一百二十一~一百二十二，临时 DB，规则分析模式）

全链：项目 → 一句话需求 → Requirement 分析 → 确认 → Approve →
Blueprint 生成 → 校验 → Approve → 编译 Scene → 落库 Scenario →
创建仿真（注入订单 → TaskPlan）→ 审阅 → 启动（Preflight）→ 运行 →
Event/Metrics → 诊断 → Evolution（NSGA-II + Headless）→ Strategy V2 →
Activation → 验证 Run → Report。
"""
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def headers(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": settings.seed_admin_password}
    )
    assert resp.status_code == 200, resp.text[:200]
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def test_golden_path_full_chain(client: TestClient, headers: dict[str, str]):
    """Golden Path：从一句话需求到报告（121 条）。"""
    # 1. 创建项目
    project = client.post("/api/v1/projects", json={"name": "GOLDEN-PATH"}, headers=headers)
    assert project.status_code == 201, project.text[:200]
    pid = project.json()["id"]

    # 2. 一句话需求 → Requirement 分析（DRAFT + 冲突/缺失检测）
    req = client.post(
        f"/api/v1/projects/{pid}/requirements/analyze",
        json={
            "requirement_text": "设计一个100×60米电商仓，日均5000单，9台AGV、3台机械臂，要求吞吐优先且避免拥堵。",
            "sources": [],
        },
        headers=headers,
    )
    assert req.status_code == 201, req.text[:300]
    rid = req.json()["id"]
    assert req.json()["profile"]["daily_orders"] == 5000

    # 3. 确认字段 → ACTIVE → Approve
    confirm = client.post(
        f"/api/v1/projects/{pid}/requirements/{rid}/confirm",
        json={"confirmed_fields": {"warehouse_area_m2": 6000, "daily_orders": 5000, "agv_count": 9, "robotic_arm_count": 3}},
        headers=headers,
    )
    assert confirm.json()["status"] == "ACTIVE"
    assert client.post(f"/api/v1/projects/{pid}/requirements/{rid}/approve", headers=headers).json()["status"] == "APPROVED"

    # 4. Blueprint 生成 → 校验 → Approve
    bp = client.post(
        f"/api/v1/projects/{pid}/blueprints/generate",
        json={"requirement_version_id": rid},
        headers=headers,
    )
    assert bp.status_code == 201, bp.text[:300]
    bid = bp.json()["id"]
    assert client.post(f"/api/v1/blueprints/{bid}/validate", headers=headers).json()["status"] == "VALID"
    assert client.post(f"/api/v1/blueprints/{bid}/approve", headers=headers).json()["status"] == "APPROVED"

    # 5. 编译 Scene + 落库 Scenario
    compiled = client.post(f"/api/v1/blueprints/{bid}/compile", headers=headers).json()
    assert compiled["scene_model"]["racks"]
    applied = client.post(
        f"/api/v1/blueprints/{bid}/apply-scene",
        json={"name": "Golden Scene"},
        headers=headers,
    )
    assert applied.status_code == 200, applied.text[:300]
    scene_id = applied.json()["scenario_id"]

    # 6. 创建仿真（注入订单 → order_set_hash → TaskPlan）
    sim = client.post(
        "/api/v1/simulations",
        json={"project_id": pid, "scenario_id": scene_id, "robot_count": 9, "order_count": 30, "random_seed": 42},
        headers=headers,
    )
    assert sim.status_code == 201, sim.text[:300]
    sid = sim.json()["id"]
    plan = client.get(f"/api/v1/simulations/{sid}/task-plan", headers=headers).json()
    assert plan["task_count"] > 0, "TaskPlan 应基于注入订单生成"
    assert plan["validation"]["status"] in ("valid", "warning")
    tasks = plan.get("tasks") or []
    assert tasks and all((t.get("suggested_route") or {}).get("nodes") for t in tasks[:5]), "任务应有真实路线"

    # 7. 审阅 → Preflight → 启动（DRAFT 拒绝由单测覆盖）
    assert client.post(f"/api/v1/simulations/{sid}/task-plan/review", json={}, headers=headers).status_code == 200
    preflight = client.get(f"/api/v1/simulations/{sid}/preflight", headers=headers).json()
    assert preflight["status"] == "PASS", preflight
    started = client.post(f"/api/v1/simulations/{sid}/control", json={"action": "start"}, headers=headers)
    assert started.status_code == 200, started.text[:300]

    # 8. 运行到完成 → Event / Metrics / Projection
    completed = client.post(
        f"/api/v1/simulations/{sid}/run-to-completion",
        json={"max_seconds": 1200},
        headers=headers,
    )
    assert completed.status_code == 200, completed.text[:300]
    assert completed.json()["status"] == "completed"
    projection = client.get(f"/api/v1/simulations/{sid}/metrics-projection", headers=headers).json()
    assert projection["orders_total"] > 0, "投影应消费订单事件"
    replay = client.post(f"/api/v1/simulations/{sid}/metrics-projection/replay", headers=headers).json()
    # Replay 后读取的投影（replay 是最终事实）必须与 replay 结果一致（117 条）
    projection_after = client.get(f"/api/v1/simulations/{sid}/metrics-projection", headers=headers).json()
    assert replay["orders_completed"] == projection_after["orders_completed"], "Replay 应与投影一致"
    assert replay["orders_total"] == projection_after["orders_total"]
    assert replay["orders_total"] == projection["orders_total"]

    # 9. 诊断（真实 Metrics）
    diagnosis = client.get(f"/api/v1/simulations/{sid}/diagnosis", headers=headers).json()
    assert "findings" in diagnosis and "rootCauses" in diagnosis and "recommendedVariables" in diagnosis

    # 10. Evolution：基于已完成 Run（NSGA-II + Headless）
    exp = client.post(
        f"/api/v1/projects/{pid}/evolutions",
        json={
            "baseline_run_id": sid,
            "mode": "FAST",
            "optimizer": "NSGA2",
        },
        headers=headers,
    )
    assert exp.status_code == 201, exp.text[:300]
    exp_id = exp.json()["id"]
    searched = client.post(f"/api/v1/evolutions/{exp_id}/start", json={}, headers=headers)
    assert searched.status_code == 200, searched.text[:300]
    # start 为后台线程执行：轮询等待候选生成（FAST 模式通常 <60s）
    import time

    items = []
    for _ in range(60):
        time.sleep(2)
        candidates = client.get(f"/api/v1/evolutions/{exp_id}/candidates", headers=headers).json()
        items = candidates if isinstance(candidates, list) else candidates.get("items", [])
        if len(items) >= 8:
            break
    assert len(items) >= 8, f"应生成至少 8 个候选（{len(items)}）"

    # 11. Strategy V2：应用候选 → 激活 → 验证 Run
    best = items[0]
    applied_strategy = client.post(
        f"/api/v1/evolutions/{exp_id}/apply/{best['id']}",
        json={"note": "Golden Path Strategy V2"},
        headers=headers,
    )
    assert applied_strategy.status_code == 200, applied_strategy.text[:300]
    strategy_payload = applied_strategy.json()
    strategy_id = (
        strategy_payload.get("id")
        or strategy_payload.get("strategy_id")
        or strategy_payload.get("version_id")
        or (strategy_payload.get("strategy_version") or {}).get("id")
    )
    assert strategy_id, applied_strategy.text[:200]
    activated = client.post(
        f"/api/v1/projects/{pid}/strategies/{strategy_id}/activate",
        json={},
        headers=headers,
    )
    assert activated.status_code == 200, activated.text[:300]

    # 12. Report（真实 Run + Projection 数据）
    kpis = client.get(f"/api/v1/reports/{sid}/kpis", headers=headers)
    assert kpis.status_code == 200
    trend = client.get(f"/api/v1/reports/{sid}/trend", headers=headers)
    assert trend.status_code == 200
    print("GOLDEN PATH PASS")
