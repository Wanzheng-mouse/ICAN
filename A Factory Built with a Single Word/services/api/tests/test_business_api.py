"""Project business API tests: orders CRUD + alerts + metrics summary"""

from fastapi.testclient import TestClient

from app.main import app, settings

settings.expose_reset_token = True


def auth(client: TestClient) -> str:
    r = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": settings.seed_admin_password},
    )
    assert r.status_code == 200
    token = r.json()["token"]
    client.headers.update({"Authorization": f"Bearer {token}"})
    return token


def make_project(client: TestClient) -> str:
    r = client.post("/api/v1/projects", json={"name": "Biz Test", "requirement": "x"})
    return r.json()["id"]


def test_order_crud_flow():
    with TestClient(app) as client:
        auth(client)
        pid = make_project(client)

        # Create
        created = client.post(
            f"/api/v1/projects/{pid}/orders",
            json={
                "type": "outbound",
                "priority": 5,
                "items": [
                    {"sku": "SKU-1001", "quantity": 2, "weight": 5.2, "package_type": "tote"},
                    {"sku": "SKU-1002", "quantity": 1, "weight": 3.1, "package_type": "carton"},
                ],
            },
        )
        assert created.status_code == 201
        order = created.json()
        assert order["status"] == "CREATED"
        assert order["order_no"].startswith("SO-")
        assert order["quantity"] == 3
        assert len(order["items"]) == 2

        oid = order["id"]

        # List with filter
        listed = client.get(f"/api/v1/projects/{pid}/orders", params={"status": "CREATED"}).json()
        assert listed["total"] >= 1
        assert any(item["id"] == oid for item in listed["items"])

        # Get detail
        detail = client.get(f"/api/v1/projects/{pid}/orders/{oid}").json()
        assert detail["id"] == oid
        assert len(detail["items"]) == 2

        # Update priority
        updated = client.put(f"/api/v1/projects/{pid}/orders/{oid}", json={"priority": 1}).json()
        assert updated["priority"] == 1

        # Illegal transition rejected
        bad = client.put(f"/api/v1/projects/{pid}/orders/{oid}", json={"status": "COMPLETED"})
        assert bad.status_code == 409

        # Legal transition
        ok = client.put(f"/api/v1/projects/{pid}/orders/{oid}", json={"status": "ALLOCATED"})
        assert ok.status_code == 200
        assert ok.json()["status"] == "ALLOCATED"

        # Delete while executing → rejected
        deleted = client.delete(f"/api/v1/projects/{pid}/orders/{oid}")
        assert deleted.status_code == 409

        # Cancel
        cancelled = client.post(f"/api/v1/projects/{pid}/orders/{oid}/cancel")
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "CANCELLED"

        # Cancel again → rejected
        again = client.post(f"/api/v1/projects/{pid}/orders/{oid}/cancel")
        assert again.status_code == 409


def test_order_soft_delete_only_when_created():
    with TestClient(app) as client:
        auth(client)
        pid = make_project(client)
        order = client.post(
            f"/api/v1/projects/{pid}/orders",
            json={"type": "inbound", "items": [{"sku": "SKU-2001", "quantity": 1}]},
        ).json()
        oid = order["id"]
        # CREATED → soft delete OK
        ok = client.delete(f"/api/v1/projects/{pid}/orders/{oid}")
        assert ok.status_code == 200
        # 已软删除 → 列表不含
        listed = client.get(f"/api/v1/projects/{pid}/orders").json()
        assert not any(item["id"] == oid for item in listed["items"])


def test_order_import_flow():
    with TestClient(app) as client:
        auth(client)
        pid = make_project(client)
        result = client.post(
            f"/api/v1/projects/{pid}/orders/import",
            json={
                "orders": [
                    {"type": "outbound", "priority": 3, "items": [{"sku": "SKU-3001", "quantity": 1}]},
                    {"type": "outbound", "priority": 4, "items": [{"sku": "SKU-3002", "quantity": 2}]},
                    {"type": "outbound", "priority": 2, "items": [{"sku": "SKU-3003", "quantity": 1, "quantity": 5}]},
                ]
            },
        )
        assert result.status_code == 200
        assert len(result.json()["created"]) >= 2


def test_alert_lifecycle():
    with TestClient(app) as client:
        auth(client)
        pid = make_project(client)
        # 创建告警（通过 service 直接调用，模拟仿真事件触发）
        from app.database import SessionLocal
        from app.models import Alert
        from app.services.business import create_alert

        db = SessionLocal()
        alert = create_alert(
            db, pid, alert_type="COLLISION_RISK", level="warning",
            message="AGV-05 与 AGV-07 存在碰撞风险", source_id="AGV-05",
        )
        db.commit()
        db.close()

        listed = client.get(f"/api/v1/projects/{pid}/alerts").json()
        assert listed["total"] >= 1
        alert_row = next(a for a in listed["items"] if a["alert_type"] == "COLLISION_RISK")
        aid = alert_row["id"]

        # ACK
        acked = client.post(f"/api/v1/projects/{pid}/alerts/{aid}", json={"action": "ack"}).json()
        assert acked["status"] == "ACKNOWLEDGED"

        # RESOLVE
        resolved = client.post(f"/api/v1/projects/{pid}/alerts/{aid}", json={"action": "resolve"}).json()
        assert resolved["status"] == "RESOLVED"
        assert resolved["resolved_at"] is not None

        # 过滤 status
        filtered = client.get(f"/api/v1/projects/{pid}/alerts", params={"status": "RESOLVED"}).json()
        assert filtered["total"] >= 1


def test_metrics_summary():
    with TestClient(app) as client:
        auth(client)
        pid = make_project(client)
        summary = client.get(f"/api/v1/projects/{pid}/metrics/summary").json()
        assert "orders_total" in summary
        assert "order_completion_rate" in summary
        assert "alerts_open" in summary
        assert "latest_run_id" in summary
        assert summary["orders_total"] == 0


def test_project_isolation():
    with TestClient(app) as client:
        auth(client)
        p1 = make_project(client)
        p2 = make_project(client)
        client.post(
            f"/api/v1/projects/{p1}/orders",
            json={"type": "outbound", "items": [{"sku": "SKU-ISO-1", "quantity": 1}]},
        )
        listed1 = client.get(f"/api/v1/projects/{p1}/orders").json()
        listed2 = client.get(f"/api/v1/projects/{p2}/orders").json()
        assert listed1["total"] == 1
        assert listed2["total"] == 0
