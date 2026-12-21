from __future__ import annotations

import os
from pathlib import Path
from uuid import uuid4

import pytest

os.environ.setdefault("YC_DATABASE_URL", "sqlite:///./test-cloudcut.db")
os.environ.setdefault("YC_MAX_RETRIES", "1")

from app.adapters.registry import available_storage_adapters, build_storage_adapter
from fastapi.testclient import TestClient

from app.db import init_db
from app.main import app


init_db()
client = TestClient(app)


def test_health_and_architecture() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

    architecture = client.get("/api/v1/architecture")
    assert architecture.status_code == 200
    body = architecture.json()
    assert len(body["core_projects"]) == 9
    assert len(body["layers"]) == 7
    assert len(body["stages"]) == 19
    assert len(body["table_names"]) == 18
    by_key = {item["key"]: item for item in body["core_projects"]}
    assert by_key["taishang-laojun"]["role"].startswith("AI文案")
    assert by_key["clipforge"]["layer"] == "AI生产服务层"
    assert by_key["mdldm-maitian"]["role"].startswith("麦田发布管理")
    assert by_key["digital-human-workbench"]["layer"] == "AI生产服务层"
    assert by_key["mdldm-maitian"]["layer"] == "核心控制层"
    assert by_key["mdldm-maitian-publisher"]["layer"] == "本地执行层"


def test_unimplemented_s3_adapter_is_not_silently_local(tmp_path: Path) -> None:
    assert available_storage_adapters() == ["local"]
    with pytest.raises(RuntimeError, match="S3 object storage adapter is not implemented"):
        build_storage_adapter("s3", tmp_path / "objects")


def test_project_workflow_task_inline_roundtrip() -> None:
    project = client.post("/api/v1/projects", json={"name": "test-project-{}".format(uuid4().hex), "description": "e2e"})
    assert project.status_code == 201, project.text
    project_id = project.json()["id"]
    updated_project = client.patch(
        "/api/v1/projects/{}".format(project_id),
        json={"description": "updated"},
    )
    assert updated_project.status_code == 200
    assert updated_project.json()["description"] == "updated"

    workflow = client.post(
        "/api/v1/projects/{}/workflows".format(project_id),
        json={"name": "breakdown", "stage_code": "N03"},
    )
    assert workflow.status_code == 201, workflow.text
    workflow_id = workflow.json()["id"]
    updated_workflow = client.put(
        "/api/v1/workflows/{}".format(workflow_id),
        json={"name": "breakdown-v2", "stage_code": "N03"},
    )
    assert updated_workflow.status_code == 200
    assert updated_workflow.json()["name"] == "breakdown-v2"

    task = client.post(
        "/api/v1/workflows/{}/tasks".format(workflow_id),
        json={"name": "parse", "task_type": "video.breakdown", "input_payload": {"uri": "demo://video"}},
    )
    assert task.status_code == 201, task.text
    task_id = task.json()["id"]
    assert task.json()["status"] == "pending"

    run = client.post("/api/v1/tasks/{}/run".format(task_id))
    assert run.status_code == 200, run.text
    assert run.json()["task"]["status"] == "succeeded"
    assert run.json()["task"]["output_payload"]["adapter"] == "inline"

    fetched = client.get("/api/v1/tasks/{}".format(task_id))
    assert fetched.status_code == 200
    assert fetched.json()["attempts"] == 1

    deleted_workflow = client.delete("/api/v1/workflows/{}".format(workflow_id))
    assert deleted_workflow.status_code == 204
    deleted_project = client.delete("/api/v1/projects/{}".format(project_id))
    assert deleted_project.status_code == 204
