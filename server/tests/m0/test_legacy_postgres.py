from __future__ import annotations

import uuid

from fastapi.testclient import TestClient


def test_legacy_v1_scaffold_routes_still_work_under_postgres_app_role(client: TestClient) -> None:
    """Compatibility surface: global legacy scaffold, explicitly migrated to RLS in M1/M2."""

    project = client.post(
        "/api/v1/projects",
        json={"name": f"legacy-pg-{uuid.uuid4().hex[:10]}", "description": "M0 compatibility"},
    )
    assert project.status_code == 201, project.text
    project_id = project.json()["id"]
    workflow = client.post(
        f"/api/v1/projects/{project_id}/workflows",
        json={"name": "legacy workflow", "stage_code": "N03"},
    )
    assert workflow.status_code == 201, workflow.text
    workflow_id = workflow.json()["id"]
    task = client.post(
        f"/api/v1/workflows/{workflow_id}/tasks",
        json={"name": "legacy inline", "task_type": "generic"},
    )
    assert task.status_code == 201, task.text
    task_id = task.json()["id"]
    run = client.post(f"/api/v1/tasks/{task_id}/run")
    assert run.status_code == 200, run.text
    assert run.json()["task"]["status"] == "succeeded"
    assert client.delete(f"/api/v1/workflows/{workflow_id}").status_code == 204
    assert client.delete(f"/api/v1/projects/{project_id}").status_code == 204
