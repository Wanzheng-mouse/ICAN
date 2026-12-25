"""Requirement 域验收（Phase B）：
- 一句话需求 → 核心字段提取（105 条验收）
- 缺失字段 MISSING_REQUIRED + suggested_value（10/11 条）
- 双文件冲突 → CONFLICT（107 条）
- confirm → ACTIVE → approve → APPROVED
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


def test_requirement_one_sentence_six_fields(client: TestClient, headers: dict[str, str]):
    """验收 105：一句话需求必须提取核心字段。"""
    project = client.post("/api/v1/projects", json={"name": "Req-105"}, headers=headers).json()
    r = client.post(
        f"/api/v1/projects/{project['id']}/requirements/analyze",
        json={
            "requirement_text": "设计一个100×60米的电商仓，日均5000单，9台AGV、3台机械臂，要求吞吐优先且避免拥堵。",
            "sources": [],
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text[:300]
    body = r.json()
    profile = body["profile"]
    assert profile.get("warehouse_area_m2") == 6000, profile
    assert profile.get("daily_orders") == 5000, profile
    assert profile.get("agv_count") == 9, profile
    assert profile.get("robotic_arm_count") == 3, profile
    assert "吞吐" in " ".join(profile.get("objectives") or []), profile
    assert profile.get("industry") == "电商", profile
    assert body["status"] == "DRAFT"


def test_requirement_field_provenance_and_missing(client: TestClient, headers: dict[str, str]):
    """验收 106/10：缺失关键字段标 MISSING_REQUIRED + 建议值（不填默认值）。"""
    project = client.post("/api/v1/projects", json={"name": "Req-106"}, headers=headers).json()
    r = client.post(
        f"/api/v1/projects/{project['id']}/requirements/analyze",
        json={"requirement_text": "建设一个电商仓库，希望效率优先。", "sources": []},
        headers=headers,
    )
    assert r.status_code == 201, r.text[:300]
    body = r.json()
    missing = (body["profile"] or {}).get("_missing_required") or []
    assert missing, "缺少关键字段应标记 MISSING_REQUIRED"
    fields = {m["field"] for m in missing}
    assert "warehouse_area_m2" in fields and "daily_orders" in fields
    assert all("suggested_value" in m for m in missing)
    assert any("缺失关键字段" in r for r in (body.get("risks") or []))


def test_requirement_conflict_detection(client: TestClient, headers: dict[str, str]):
    """验收 107：两个来源给出不同面积 → CONFLICT（不静默覆盖）。"""
    project = client.post("/api/v1/projects", json={"name": "Req-107"}, headers=headers).json()
    r = client.post(
        f"/api/v1/projects/{project['id']}/requirements/analyze",
        json={
            "requirement_text": "电商仓库需求，请分析面积、订单与设备配置。",
            "sources": [
                {"kind": "other", "name": "file_a.txt", "content": "仓库面积 6000 平方米"},
                {"kind": "other", "name": "file_b.txt", "content": "仓库面积 8000 平方米"},
            ],
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text[:300]
    version_id = r.json()["id"]
    conflicts = client.get(
        f"/api/v1/projects/{project['id']}/requirements/{version_id}/conflicts", headers=headers
    ).json()
    assert conflicts, "双文件面积冲突应产生 CONFLICT"
    assert any(
        c["conflict_type"] == "conflict" and "面积" in (c.get("description") or "") for c in conflicts
    )
    assert all(c["resolved"] is False for c in conflicts)


def test_requirement_confirm_approve_chain(client: TestClient, headers: dict[str, str]):
    """确认字段 → ACTIVE；approve → APPROVED。"""
    project = client.post("/api/v1/projects", json={"name": "Req-Confirm"}, headers=headers).json()
    r = client.post(
        f"/api/v1/projects/{project['id']}/requirements/analyze",
        json={"requirement_text": "建设一个电商仓库，希望效率优先。", "sources": []},
        headers=headers,
    )
    version_id = r.json()["id"]
    denied = client.post(
        f"/api/v1/projects/{project['id']}/requirements/{version_id}/approve", headers=headers
    )
    assert denied.status_code == 409
    confirm = client.post(
        f"/api/v1/projects/{project['id']}/requirements/{version_id}/confirm",
        json={"confirmed_fields": {"warehouse_area_m2": 6000, "daily_orders": 5000, "tote_agv_count": 9}},
        headers=headers,
    )
    assert confirm.status_code == 200
    body = confirm.json()
    assert body["status"] == "ACTIVE"
    assert body["profile"]["warehouse_area_m2"] == 6000
    assert body["profile"].get("_missing_required") is None
    approved = client.post(
        f"/api/v1/projects/{project['id']}/requirements/{version_id}/approve", headers=headers
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED"
    assert approved.json().get("approved_at")
