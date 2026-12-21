from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.contexts.ai_capability_cost.adapters.sqlalchemy_service import budget_service
from conftest import add_member, auth_header

BASE = "/api/v1/workspace"


def create_project(client: TestClient, session: dict, name: str | None = None, description: str = "") -> dict:
    response = client.post(
        f"{BASE}/projects", headers=auth_header(session),
        json={"name": name or f"项目-{uuid.uuid4().hex[:8]}", "description": description},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_project_crud_search_filter_archive_restore_and_rbac(client: TestClient, register) -> None:
    owner = register(tenant_name="项目权限租户")
    creator = add_member(client, owner, "creator")
    reviewer = add_member(client, owner, "reviewer")
    operator = add_member(client, owner, "operator")
    outsider = register(tenant_name="外部租户")

    alpha = create_project(client, owner, "Alpha Spring Launch", "春季新品短视频")
    beta = create_project(client, owner, "Beta Archive", "历史项目")
    updated = client.patch(
        f"{BASE}/projects/{beta['id']}", headers=auth_header(owner), json={"description": "已编辑说明"}
    )
    assert updated.status_code == 200 and updated.json()["description"] == "已编辑说明"
    assert updated.json()["version"] == 2
    searched = client.get(f"{BASE}/projects?search=Spring", headers=auth_header(owner))
    assert searched.status_code == 200
    assert searched.json()["total"] == 1 and searched.json()["items"][0]["id"] == alpha["id"]

    archived = client.delete(f"{BASE}/projects/{beta['id']}", headers=auth_header(owner))
    assert archived.status_code == 200 and archived.json()["status"] == "archived"
    active = client.get(f"{BASE}/projects?status=active&limit=100", headers=auth_header(owner)).json()
    archived_list = client.get(f"{BASE}/projects?status=archived&limit=100", headers=auth_header(owner)).json()
    assert beta["id"] not in {item["id"] for item in active["items"]}
    assert beta["id"] in {item["id"] for item in archived_list["items"]}
    edit_archived = client.patch(f"{BASE}/projects/{beta['id']}", headers=auth_header(owner), json={"name": "no"})
    assert edit_archived.status_code == 409
    assert edit_archived.json()["error"]["code"] == "project_archived"
    denied_restore = client.post(f"{BASE}/projects/{beta['id']}/restore", headers=auth_header(creator))
    assert denied_restore.status_code == 403
    restored = client.post(f"{BASE}/projects/{beta['id']}/restore", headers=auth_header(owner))
    assert restored.status_code == 200 and restored.json()["status"] == "active"

    for member, role in ((reviewer, "reviewer"), (operator, "operator")):
        can_read = client.get(f"{BASE}/projects/{alpha['id']}", headers=auth_header(member))
        assert can_read.status_code == 200
        denied = client.post(f"{BASE}/projects", headers=auth_header(member), json={"name": "forbidden"})
        assert denied.status_code == 403
        assert client.patch(f"{BASE}/projects/{alpha['id']}", headers=auth_header(member), json={"name": "x"}).status_code == 403
        assert client.delete(f"{BASE}/projects/{alpha['id']}", headers=auth_header(member)).status_code == 403

    own = create_project(client, creator, "Creator 自己的项目")
    creator_list = client.get(f"{BASE}/projects?status=all&limit=100", headers=auth_header(creator)).json()
    assert creator_list["total"] == 1 and creator_list["items"][0]["id"] == own["id"]
    assert client.get(f"{BASE}/projects/{alpha['id']}", headers=auth_header(creator)).status_code == 404
    assert client.patch(f"{BASE}/projects/{own['id']}", headers=auth_header(creator), json={"name": "Creator 改名"}).status_code == 200
    assert client.delete(f"{BASE}/projects/{own['id']}", headers=auth_header(creator)).json()["status"] == "archived"
    assert client.post(f"{BASE}/projects/{own['id']}/restore", headers=auth_header(creator)).status_code == 403
    assert client.post(f"{BASE}/projects/{own['id']}/restore", headers=auth_header(owner)).status_code == 200

    # Cross-tenant reads/writes are hidden even with a correct UUID.
    for method, path, body in (
        ("get", f"{BASE}/projects/{alpha['id']}", None),
        ("patch", f"{BASE}/projects/{alpha['id']}", {"name": "stolen"}),
        ("delete", f"{BASE}/projects/{alpha['id']}", None),
        ("post", f"{BASE}/projects/{alpha['id']}/restore", None),
    ):
        response = getattr(client, method)(path, headers=auth_header(outsider), **({"json": body} if body else {}))
        assert response.status_code == 404
    outsider_list = client.get(f"{BASE}/projects?status=all", headers=auth_header(outsider)).json()
    assert alpha["id"] not in {item["id"] for item in outsider_list["items"]}

    owner_overview = client.get(f"{BASE}/overview", headers=auth_header(owner)).json()
    creator_overview = client.get(f"{BASE}/overview", headers=auth_header(creator)).json()
    assert owner_overview["projects"]["active"] == 3
    assert creator_overview["projects"]["active"] == 1
    assert creator_overview["projects"]["archived"] == 0


def test_create_video_and_budget_are_atomic_and_archive_never_resets_limit(client: TestClient, register, monkeypatch) -> None:
    owner = register(tenant_name="视频预算租户")
    headers = auth_header(owner)
    lowered = client.patch("/api/v1/tenants/current", headers=headers, json={"default_video_limit_fen": 700})
    assert lowered.status_code == 200 and lowered.json()["default_video_limit_fen"] == 700
    project = create_project(client, owner, "原子性项目")

    created = client.post(
        f"{BASE}/projects/{project['id']}/videos",
        headers=headers,
        json={"title": "第一条测试视频", "description": "创建预算", "target_duration_seconds": 30, "aspect_ratio": "9:16"},
    )
    assert created.status_code == 201, created.text
    video = created.json()
    assert video["status"] == "active" and video["budget_status"] == "active"
    assert video["limit_fen"] == 700 and video["remaining_fen"] == 700 and video["hard_cap_fen"] == 1000
    assert video["budget_id"]
    budgets = client.get("/api/v1/budgets?limit=100", headers=headers).json()
    budget = next(item for item in budgets["items"] if item["id"] == video["budget_id"])
    assert budget["video_id"] == video["id"] and budget["limit_fen"] == 700

    archived_project = client.delete(f"{BASE}/projects/{project['id']}", headers=headers)
    assert archived_project.status_code == 200
    no_video_in_archived = client.post(
        f"{BASE}/projects/{project['id']}/videos", headers=headers, json={"title": "不应创建"}
    )
    assert no_video_in_archived.status_code == 409
    assert no_video_in_archived.json()["error"]["code"] == "project_archived"
    assert client.post(f"{BASE}/projects/{project['id']}/restore", headers=headers).status_code == 200

    archived_video = client.delete(f"{BASE}/videos/{video['id']}", headers=headers)
    assert archived_video.status_code == 200
    assert archived_video.json()["status"] == "archived"
    assert archived_video.json()["budget_id"] == video["budget_id"] and archived_video.json()["limit_fen"] == 700
    restored_video = client.post(f"{BASE}/videos/{video['id']}/restore", headers=headers)
    assert restored_video.status_code == 200
    assert restored_video.json()["budget_id"] == video["budget_id"]
    assert restored_video.json()["limit_fen"] == 700 and restored_video.json()["remaining_fen"] == 700
    budget_after_restore = client.get(f"/api/v1/budgets/{video['budget_id']}", headers=headers).json()
    assert budget_after_restore["spent_fen"] == 0 and budget_after_restore["remaining_fen"] == 700

    second = client.post(f"{BASE}/projects/{project['id']}/videos", headers=headers, json={"title": "第二条视频"})
    assert second.status_code == 201
    assert second.json()["budget_id"] != video["budget_id"] and second.json()["limit_fen"] == 700
    invalid = client.post(
        f"{BASE}/projects/{project['id']}/videos", headers=headers, json={"title": "四条", "aspect_ratio": "4:3"}
    )
    assert invalid.status_code == 422
    videos = client.get(f"{BASE}/projects/{project['id']}/videos?status=all", headers=headers).json()
    assert videos["total"] == 2

    # Force a failure after the video flush: the surrounding tenant transaction must roll both back.
    original = budget_service.create_budget_in_session

    def explode(*args, **kwargs):
        raise RuntimeError("injected budget creation failure")

    monkeypatch.setattr(budget_service, "create_budget_in_session", explode)
    with pytest.raises(RuntimeError):
        client.post(f"{BASE}/projects/{project['id']}/videos", headers=headers, json={"title": "回滚视频"})
    monkeypatch.setattr(budget_service, "create_budget_in_session", original)
    after_failure = client.get(f"{BASE}/projects/{project['id']}/videos?status=all", headers=headers).json()
    after_failure_budgets = client.get("/api/v1/budgets?limit=100", headers=headers).json()
    assert after_failure["total"] == 2
    assert after_failure_budgets["aggregate"]["budget_count"] == 2
    assert all(item["title"] != "回滚视频" for item in after_failure["items"])


def test_video_permissions_tenant_archive_and_creator_rbac(client: TestClient, register) -> None:
    owner = register(tenant_name="视频角色租户")
    creator = add_member(client, owner, "creator")
    creator_two = add_member(client, owner, "creator")
    reviewer = add_member(client, owner, "reviewer")
    operator = add_member(client, owner, "operator")
    outsider = register(tenant_name="视频外部租户")
    owner_project = create_project(client, owner, "Owner 项目")
    creator_own = create_project(client, creator, "Creator 项目")

    creator_video = client.post(
        f"{BASE}/projects/{creator_own['id']}/videos", headers=auth_header(creator), json={"title": "自己的视频"}
    )
    assert creator_video.status_code == 201
    video = creator_video.json()
    assert client.get(f"{BASE}/videos/{video['id']}", headers=auth_header(owner)).status_code == 200
    assert client.get(f"{BASE}/videos/{video['id']}", headers=auth_header(creator_two)).status_code == 404
    assert client.get(f"{BASE}/videos/{video['id']}", headers=auth_header(outsider)).status_code == 404
    assert client.post(f"{BASE}/projects/{creator_own['id']}/videos", headers=auth_header(creator_two), json={"title": "nope"}).status_code == 404
    assert client.post(f"{BASE}/projects/{owner_project['id']}/videos", headers=auth_header(creator), json={"title": "nope"}).status_code == 404
    assert client.post(f"{BASE}/projects/{owner_project['id']}/videos", headers=auth_header(reviewer), json={"title": "nope"}).status_code == 403
    assert client.post(f"{BASE}/projects/{owner_project['id']}/videos", headers=auth_header(operator), json={"title": "nope"}).status_code == 403
    assert client.patch(f"{BASE}/videos/{video['id']}", headers=auth_header(reviewer), json={"title": "x"}).status_code == 403
    assert client.patch(f"{BASE}/videos/{video['id']}", headers=auth_header(operator), json={"title": "x"}).status_code == 403
    edited = client.patch(f"{BASE}/videos/{video['id']}", headers=auth_header(creator), json={"title": "改名视频", "description": "ok"})
    assert edited.status_code == 200 and edited.json()["title"] == "改名视频"
    archived = client.delete(f"{BASE}/videos/{video['id']}", headers=auth_header(creator))
    assert archived.status_code == 200 and archived.json()["status"] == "archived"
    assert client.patch(f"{BASE}/videos/{video['id']}", headers=auth_header(creator), json={"title": "x"}).status_code == 409
    assert client.post(f"{BASE}/videos/{video['id']}/restore", headers=auth_header(creator)).status_code == 403
    assert client.post(f"{BASE}/videos/{video['id']}/restore", headers=auth_header(owner)).status_code == 200
    assert client.post(f"{BASE}/videos/{video['id']}/restore", headers=auth_header(outsider)).status_code == 404
