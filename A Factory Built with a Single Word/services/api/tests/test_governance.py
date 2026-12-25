"""Phase F 验收：系统健康检查 + 数据治理 + 事件分层。"""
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


def test_system_health_check(client: TestClient, headers: dict[str, str]):
    """方案 79~80：14 项健康检查，等级 PASS/WARN/FAIL。"""
    r = client.get("/api/v1/system/health", headers=headers)
    assert r.status_code == 200, r.text[:300]
    body = r.json()
    assert body["status"] in ("PASS", "FAIL")
    assert len(body["checks"]) >= 12
    names = {c["name"] for c in body["checks"]}
    for expected in ("Database", "Requirement", "Blueprint", "Scene", "Graph", "TaskPlan", "Activation", "Simulation", "Event Ledger", "MetricProjection", "AI Provider", "Evolution"):
        assert expected in names, f"缺少检查项 {expected}"
    assert all(c["level"] in ("PASS", "WARN", "FAIL") for c in body["checks"])


def test_cleanup_dry_run(client: TestClient, headers: dict[str, str]):
    """方案 88~93：清理任务 dry-run 可执行且不删数据。"""
    r = client.post("/api/v1/system/cleanup?dry_run=true", headers=headers)
    assert r.status_code == 200, r.text[:300]
    body = r.json()
    assert "events" in body and "logs_deleted" in body and "soft_deleted_files" in body
    # AUDIT_EVENT 永不被清理
    assert "AUDIT_EVENT" not in body["events"] or body["events"]["AUDIT_EVENT"] is None


def test_event_layer_column(client: TestClient, headers: dict[str, str]):
    """事件分层字段存在（DOMAIN_EVENT 默认）。"""
    import sqlite3

    con = sqlite3.connect(settings.database_url.replace("sqlite:///", ""))
    columns = [r[1] for r in con.execute("PRAGMA table_info(business_events)")]
    assert "event_layer" in columns
    layers = [r[0] for r in con.execute("SELECT DISTINCT event_layer FROM business_events")]
    assert all(l in ("AUDIT_EVENT", "DOMAIN_EVENT", "HIGH_FREQUENCY_TELEMETRY") for l in layers)
