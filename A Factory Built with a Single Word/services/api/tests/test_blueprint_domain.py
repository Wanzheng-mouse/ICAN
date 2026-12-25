"""Blueprint 域验收（Phase C，方案 108-112）：
- Requirement Approved → Blueprint 生成 → VALID（无重叠/通道合法）
- aisle 0.5m → INVALID（109 条）
- Approve → Compile → Scene 确定性（同 hash 同结果，111 条）
- Graph 单向边存在 + 无对角边 + BFS 真实路径（112 条）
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


def _approved_requirement(client: TestClient, headers: dict[str, str], name: str) -> str:
    project = client.post("/api/v1/projects", json={"name": name}, headers=headers).json()
    pid = project["id"]
    r = client.post(
        f"/api/v1/projects/{pid}/requirements/analyze",
        json={
            "requirement_text": "设计一个100×60米的电商仓，日均5000单，9台AGV、3台机械臂，要求吞吐优先且避免拥堵。",
            "sources": [],
        },
        headers=headers,
    )
    vid = r.json()["id"]
    client.post(
        f"/api/v1/projects/{pid}/requirements/{vid}/confirm",
        json={"confirmed_fields": {"warehouse_area_m2": 6000, "daily_orders": 5000, "agv_count": 9, "robotic_arm_count": 3}},
        headers=headers,
    )
    client.post(f"/api/v1/projects/{pid}/requirements/{vid}/approve", headers=headers)
    return pid, vid


def test_blueprint_generate_validate_approve_compile(client: TestClient, headers: dict[str, str]):
    """验收 108/110/111：Requirement Approved → Blueprint → VALID → APPROVED → Scene 确定性。"""
    pid, vid = _approved_requirement(client, headers, "BP-108")
    gen = client.post(
        f"/api/v1/projects/{pid}/blueprints/generate",
        json={"requirement_version_id": vid},
        headers=headers,
    )
    assert gen.status_code == 201, gen.text[:300]
    bid = gen.json()["id"]
    assert gen.json()["status"] == "DRAFT"

    # 未校验直接 approve → 409（DRAFT）
    denied = client.post(f"/api/v1/blueprints/{bid}/approve", headers=headers)
    assert denied.status_code == 409

    # 校验 → VALID（无重叠/通道合法/Workcell 合法）
    val = client.post(f"/api/v1/blueprints/{bid}/validate", headers=headers)
    assert val.status_code == 200
    body = val.json()
    assert body["status"] == "VALID", body
    assert not any(i["code"] == "RACK_OVERLAP" for i in body.get("issues", []))

    approved = client.post(f"/api/v1/blueprints/{bid}/approve", headers=headers)
    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED"

    # 编译 → SceneModel；重复编译 hash 一致（111 条确定性）
    comp1 = client.post(f"/api/v1/blueprints/{bid}/compile", headers=headers).json()
    comp2 = client.post(f"/api/v1/blueprints/{bid}/compile", headers=headers).json()
    assert comp1["scene_hash"] == comp2["scene_hash"]
    model = comp1["scene_model"]
    assert model["racks"], "Scene 应包含货架"
    assert model["zones"] and model["workcells"]
    # 静态实体带业务 ID（方案 38）
    assert all(r["rackId"] for r in model["racks"])
    assert all(w["workcellId"] for w in model["workcells"])

    # Graph：单向边存在 + 无对角边 + BFS 真实路径（112 条）
    graph = model["navigationGraph"]
    edges = graph.get("edges") or []
    one_way = [e for e in edges if e.get("direction") == "one_way"]
    assert one_way, "应存在单向边"
    diagonals = [e for e in edges if abs(e["length"] - graph["grid_size"] * 1.414) < 0.1]
    assert not diagonals, "不应存在对角边"

    def _bfs(start: str, goal: str) -> list[str]:
        from collections import deque

        adj: dict[str, list[str]] = {}
        for e in edges:
            adj.setdefault(e["from"], []).append(e["to"])
            if e.get("direction") == "two_way":
                adj.setdefault(e["to"], []).append(e["from"])
        queue = deque([start])
        parent = {start: None}
        while queue:
            cur = queue.popleft()
            if cur == goal:
                break
            for nxt in adj.get(cur, []):
                if nxt not in parent:
                    parent[nxt] = cur
                    queue.append(nxt)
        path = []
        cur = goal
        while cur is not None:
            path.append(cur)
            cur = parent.get(cur)
        return path[::-1] if path and path[-1] == start else []

    nodes = graph.get("nodes") or []
    assert len(nodes) >= 2
    path = _bfs(nodes[0]["id"], nodes[-1]["id"])
    assert path, "BFS 应能找到真实路径"


def test_blueprint_invalid_narrow_aisle(client: TestClient, headers: dict[str, str]):
    """验收 109：人为设置 aisle 0.5m → INVALID。"""
    pid, vid = _approved_requirement(client, headers, "BP-109")
    gen = client.post(
        f"/api/v1/projects/{pid}/blueprints/generate",
        json={"requirement_version_id": vid},
        headers=headers,
    ).json()
    bid = gen["id"]
    # 篡改通道宽度为 0.5m（物理尺度 1:1 米）
    from copy import deepcopy

    from app.database import SessionLocal
    from app.models import WarehouseBlueprintVersion

    with SessionLocal() as db:
        version = db.get(WarehouseBlueprintVersion, bid)
        blueprint = deepcopy(version.blueprint)  # 新对象才能被 SQLAlchemy 检测变更
        for aisle in blueprint.get("aisles") or []:
            aisle["width"] = 0.5
        version.blueprint = blueprint
        db.commit()

    val = client.post(f"/api/v1/blueprints/{bid}/validate", headers=headers)
    body = val.json()
    assert body["status"] == "INVALID", body
    assert any(i["code"] == "AISLE_TOO_NARROW" for i in body.get("issues", []))


def test_blueprint_apply_scene(client: TestClient, headers: dict[str, str]):
    """Blueprint → 编辑器 Scenario 落库（复用 Scenario 表，不建第二套 Domain）。"""
    pid, vid = _approved_requirement(client, headers, "BP-Apply")
    gen = client.post(
        f"/api/v1/projects/{pid}/blueprints/generate",
        json={"requirement_version_id": vid},
        headers=headers,
    ).json()
    bid = gen["id"]
    client.post(f"/api/v1/blueprints/{bid}/validate", headers=headers)
    client.post(f"/api/v1/blueprints/{bid}/approve", headers=headers)
    applied = client.post(
        f"/api/v1/blueprints/{bid}/apply-scene",
        json={"name": "Blueprint 场景"},
        headers=headers,
    )
    assert applied.status_code == 200, applied.text[:300]
    body = applied.json()
    assert body["scenario_id"]
    assert body["components"] > 0
    # 场景可被读取（编辑器兼容）
    scenes = client.get(f"/api/v1/projects/{pid}/scenes", headers=headers).json()
    assert any(s["id"] == body["scenario_id"] for s in scenes)
