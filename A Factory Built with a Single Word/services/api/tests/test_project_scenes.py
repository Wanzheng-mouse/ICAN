"""项目级场景接口测试：scenes / scenes/active / active-scene"""

from fastapi.testclient import TestClient

from app.main import app, settings


def authenticate(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": settings.seed_admin_password},
    )
    assert response.status_code == 200
    client.headers.update({"Authorization": f"Bearer {response.json()['token']}"})


def test_project_scenes_flow():
    """CASE: 创建项目 → 无场景时 active 返回 null → 创建场景 → active 返回场景 → 切换 active"""
    with TestClient(app) as client:
        authenticate(client)
        project = client.post(
            "/api/v1/projects", json={"name": "Scene Flow Test", "requirement": "test"}
        ).json()
        pid = project["id"]

        # 项目无场景 → active 返回 null（不允许 500）
        empty = client.get(f"/api/v1/projects/{pid}/scenes/active")
        assert empty.status_code == 200
        assert empty.json() is None

        # 场景列表为空
        scenes = client.get(f"/api/v1/projects/{pid}/scenes")
        assert scenes.status_code == 200
        assert scenes.json() == []

        # 创建场景 A
        created = client.post(
            f"/api/v1/projects/{pid}/scenes",
            json={"project_id": pid, "name": "Scene A", "data": {}},
        )
        assert created.status_code == 201
        scene_a = created.json()
        assert scene_a["project_id"] == pid

        # active 自动指向新场景
        active = client.get(f"/api/v1/projects/{pid}/scenes/active")
        assert active.status_code == 200
        assert active.json()["id"] == scene_a["id"]

        # 创建场景 B 后手动切换 active 回 A
        scene_b = client.post(
            f"/api/v1/projects/{pid}/scenes",
            json={"project_id": pid, "name": "Scene B", "data": {}},
        ).json()
        switched = client.put(
            f"/api/v1/projects/{pid}/active-scene", json={"scene_id": scene_a["id"]}
        )
        assert switched.status_code == 200
        assert switched.json()["active_scene_id"] == scene_a["id"]
        active2 = client.get(f"/api/v1/projects/{pid}/scenes/active")
        assert active2.json()["id"] == scene_a["id"]

        # active-scene 不存在 → 404（而非 500）
        bad = client.put(f"/api/v1/projects/{pid}/active-scene", json={"scene_id": "no-such-scene"})
        assert bad.status_code == 404

        # 场景列表包含全部场景
        final = client.get(f"/api/v1/projects/{pid}/scenes")
        assert [s["id"] for s in final.json()] == [scene_b["id"], scene_a["id"]]

        # 项目响应体包含 active_scene_id
        project_read = client.get(f"/api/v1/projects/{pid}").json()
        assert project_read["active_scene_id"] == scene_a["id"]


def test_project_scenes_require_auth():
    with TestClient(app) as client:
        resp = client.get("/api/v1/projects/project-none/scenes")
        assert resp.status_code == 401 or resp.status_code == 403
