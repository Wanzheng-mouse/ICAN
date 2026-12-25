from fastapi.testclient import TestClient

from app.domain import ScenarioService
from app.main import app, settings


def _authenticate(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": settings.seed_admin_password},
    )
    assert response.status_code == 200
    client.headers.update({"Authorization": f"Bearer {response.json()['token']}"})


def test_async_analysis_candidates_and_apply_are_one_persisted_chain(monkeypatch):
    monkeypatch.setattr(settings, "agnes_api_key", "")
    requirement = (
        "warehouse area 6000 sqm, daily orders 8000, peak 1200 orders per hour, "
        "SKU 3000, tote AGV 12, pallet AGV 4, robotic arms 3, "
        "picking stations 6, chargers 4"
    )
    with TestClient(app) as client:
        _authenticate(client)
        project = client.post(
            "/api/v1/projects", json={"name": "Generated warehouse", "requirement": requirement}
        ).json()
        started = client.post(
            "/api/v1/generation/analyze-async",
            json={"requirement": requirement, "project_id": project["id"], "sources": []},
        )
        assert started.status_code == 202
        job_id = started.json()["job_id"]
        analysis = client.get(f"/api/v1/generation/{job_id}")
        assert analysis.status_code == 200
        assert analysis.json()["status"] == "analyzed"

        generated = client.post(f"/api/v1/generation/{job_id}/candidates")
        assert generated.status_code == 200
        candidates = generated.json()["candidates"]
        assert [item["strategy"] for item in candidates] == [
            "balanced", "throughput", "energy_saver"
        ]
        assert len({str(item["data"]) for item in candidates}) == 3
        for candidate in candidates:
            _, validation = ScenarioService().validate_raw(candidate["data"])
            assert validation.valid, validation.errors

        chosen = candidates[0]
        applied = client.post(
            f"/api/v1/generation/{job_id}/candidates/{chosen['id']}/apply",
            json={"project_id": project["id"], "name": "Applied intelligent scene"},
        )
        assert applied.status_code == 201
        assert applied.json()["data"] == chosen["data"]
        project_after = client.get(f"/api/v1/projects/{project['id']}").json()
        assert project_after["active_scene_id"] == applied.json()["id"]