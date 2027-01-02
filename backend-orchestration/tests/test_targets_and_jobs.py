from fastapi.testclient import TestClient

from tests.conftest import bearer


def test_target_crud_requires_authentication(client: TestClient, registered_user: tuple[dict, str]) -> None:
    token = registered_user[1]
    payload = {"name": "Example", "identifier": "example.com", "type": "SERVER"}

    assert client.post("/api/targets", json=payload).status_code == 403

    created = client.post("/api/targets", headers=bearer(token), json=payload)
    assert created.status_code == 201
    target = created.json()
    assert target["identifier"] == "example.com"

    duplicate = client.post("/api/targets", headers=bearer(token), json=payload)
    assert duplicate.status_code == 409

    listed = client.get("/api/targets", headers=bearer(token))
    assert listed.status_code == 200
    assert [item["target_id"] for item in listed.json()] == [target["target_id"]]

    fetched = client.get(f"/api/targets/{target['target_id']}", headers=bearer(token))
    assert fetched.status_code == 200
    assert fetched.json() == target
    assert client.get("/api/targets/9999", headers=bearer(token)).status_code == 404


def test_diagnosis_job_creation_and_owner_access(
    client: TestClient,
    registered_user: tuple[dict, str],
    registered_admin: tuple[dict, str],
    monkeypatch,
) -> None:
    user, token = registered_user
    admin, admin_token = registered_admin
    target_response = client.post(
        "/api/targets",
        headers=bearer(token),
        json={"name": "Example", "identifier": "example.com", "type": "SERVER"},
    )
    target_id = target_response.json()["target_id"]

    queued_tasks = []

    def capture_task(self, func, *args, **kwargs):
        queued_tasks.append((func, args, kwargs))

    monkeypatch.setattr("starlette.background.BackgroundTasks.add_task", capture_task)
    created = client.post(
        "/api/diagnosis-jobs",
        headers=bearer(token),
        json={"target_id": target_id, "probes": ["dns"], "ports": [443]},
    )
    assert created.status_code == 202
    job = created.json()
    assert job["status"] == "QUEUED"
    assert queued_tasks and queued_tasks[0][1][1] == "example.com"

    missing_target = client.post(
        "/api/diagnosis-jobs",
        headers=bearer(token),
        json={"target_id": 9999},
    )
    assert missing_target.status_code == 404

    own_job = client.get(f"/api/diagnosis-jobs/{job['job_id']}", headers=bearer(token))
    assert own_job.status_code == 200
    assert own_job.json()["job_id"] == job["job_id"]

    forbidden = client.get(
        f"/api/diagnosis-jobs/{job['job_id']}", headers=bearer(admin_token)
    )
    # Admins can read any individual job, so this is allowed.
    assert forbidden.status_code == 200

    user_history = client.get(f"/api/diagnosis-jobs/user/{user['user_id']}", headers=bearer(token))
    assert user_history.status_code == 200
    assert [item["job_id"] for item in user_history.json()] == [job["job_id"]]

    denied_history = client.get(f"/api/diagnosis-jobs/user/{admin['user_id']}", headers=bearer(token))
    assert denied_history.status_code == 403

    admin_history = client.get("/api/diagnosis-jobs", headers=bearer(admin_token))
    assert admin_history.status_code == 200
    assert [item["job_id"] for item in admin_history.json()] == [job["job_id"]]


def test_approval_endpoint_is_admin_only_and_records_decisions(
    client: TestClient,
    registered_user: tuple[dict, str],
    registered_admin: tuple[dict, str],
    monkeypatch,
) -> None:
    user_token = registered_user[1]
    admin, admin_token = registered_admin
    target = client.post(
        "/api/targets",
        headers=bearer(user_token),
        json={"name": "Example", "identifier": "example.com", "type": "SERVER"},
    ).json()

    def capture_task(self, func, *args, **kwargs):
        return None

    monkeypatch.setattr("starlette.background.BackgroundTasks.add_task", capture_task)
    job = client.post(
        "/api/diagnosis-jobs",
        headers=bearer(user_token),
        json={"target_id": target["target_id"]},
    ).json()
    approval_url = f"/api/diagnosis-jobs/{job['job_id']}/approval"
    payload = {"decision": "APPROVED", "remediation_action": "Review and apply manually"}

    assert client.post(approval_url, headers=bearer(user_token), json=payload).status_code == 403
    created = client.post(approval_url, headers=bearer(admin_token), json=payload)
    assert created.status_code == 201
    assert created.json()["decision"] == "APPROVED"
    assert created.json()["user_id"] == admin["user_id"]

    listed = client.get(approval_url, headers=bearer(admin_token))
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["remediation_action"] == payload["remediation_action"]

    missing_job = client.post(
        "/api/diagnosis-jobs/00000000-0000-0000-0000-000000000000/approval",
        headers=bearer(admin_token),
        json=payload,
    )
    assert missing_job.status_code == 404
