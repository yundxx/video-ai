from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from conftest import OBJECT_ROOT, add_member, auth_header

BASE = "/api/v1/workspace"
APP_DSN = "postgresql://cloudcut_app:cloudcut_local_dev@127.0.0.1:55432/cloudcut_test"
OWNER_DSN = "postgresql://cloudcut_owner@127.0.0.1:55432/cloudcut_test"
MIME = {".png": "image/png", ".wav": "audio/wav", ".mp4": "video/mp4"}


def project_for(client: TestClient, session: dict, name: str = "素材项目") -> dict:
    response = client.post(f"{BASE}/projects", headers=auth_header(session), json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()


def upload(
    client: TestClient,
    session: dict,
    project_id: str,
    path: Path,
    *,
    name: str | None = None,
    video_id: str | None = None,
    expected: int = 201,
) -> dict:
    data = {}
    if video_id:
        data["video_id"] = video_id
    response = client.post(
        f"{BASE}/projects/{project_id}/assets",
        headers=auth_header(session),
        files={"file": (name or path.name, path.read_bytes(), MIME.get(path.suffix, "application/octet-stream"))},
        data=data,
    )
    assert response.status_code == expected, response.text
    return response.json()


def test_local_assets_probe_dedup_content_validation_limits_and_paths(
    client: TestClient, register, media_fixtures
) -> None:
    owner = register(tenant_name="素材上传租户")
    headers = auth_header(owner)
    project = project_for(client, owner)
    video = client.post(
        f"{BASE}/projects/{project['id']}/videos", headers=headers, json={"title": "素材归属视频"}
    ).json()

    image_bytes = media_fixtures["image"].read_bytes()
    image_resp = upload(client, owner, project["id"], media_fixtures["image"])
    image = image_resp["asset"]
    assert image_resp["deduplicated"] is False
    assert image["kind"] == "image" and image["media_type"] == "image/png"
    assert image["size_bytes"] == len(image_bytes) and image["sha256"] == hashlib.sha256(image_bytes).hexdigest()
    assert image["media_metadata"]["width"] == 64 and image["media_metadata"]["height"] == 48
    assert image["source"] == "local_upload" and image["authorization_state"] == "none"
    assert image["object_key"].startswith(f"tenants/{owner['active_tenant_id']}/assets/")
    blob_path = OBJECT_ROOT / image["object_key"]
    assert blob_path.is_file() and blob_path.read_bytes() == image_bytes

    duplicate = upload(client, owner, project["id"], media_fixtures["image"])
    assert duplicate["deduplicated"] is True
    assert duplicate["asset"]["id"] != image["id"]
    assert duplicate["asset"]["sha256"] == image["sha256"]
    assert duplicate["asset"]["object_key"] == image["object_key"]
    assert len(list((OBJECT_ROOT / "tenants" / owner["active_tenant_id"]).rglob("*.png"))) == 1

    audio = upload(client, owner, project["id"], media_fixtures["audio"])["asset"]
    assert audio["kind"] == "audio" and audio["media_type"] == "audio/wav"
    assert audio["media_metadata"]["codec_name"] == "pcm_s16le"
    assert audio["media_metadata"]["sample_rate"] == 44100
    assert 0.2 <= audio["media_metadata"]["duration_seconds"] <= 0.3
    video_asset = upload(client, owner, project["id"], media_fixtures["video"], video_id=video["id"])["asset"]
    assert video_asset["kind"] == "video" and video_asset["video_id"] == video["id"]
    assert video_asset["media_metadata"]["width"] == 64 and video_asset["media_metadata"]["height"] == 48
    assert video_asset["media_metadata"]["codec_name"] == "h264"
    assert 0.25 <= video_asset["media_metadata"]["duration_seconds"] <= 0.4

    for asset, source_path in ((image, media_fixtures["image"]), (audio, media_fixtures["audio"]), (video_asset, media_fixtures["video"])):
        content = client.get(f"{BASE}/assets/{asset['id']}/content", headers=headers)
        assert content.status_code == 200
        assert content.content == source_path.read_bytes()
        assert content.headers["content-type"].startswith(asset["media_type"])

    outsider = register(tenant_name="素材外部租户")
    assert client.get(f"{BASE}/assets/{image['id']}", headers=auth_header(outsider)).status_code == 404
    assert client.get(f"{BASE}/assets/{image['id']}/content", headers=auth_header(outsider)).status_code == 404

    bad_ext = upload(client, owner, project["id"], media_fixtures["image"], name="payload.txt", expected=415)
    assert bad_ext["error"]["code"] == "unsupported_media_type"
    bad_content = upload(client, owner, project["id"], media_fixtures["audio"], name="fake.png", expected=422)
    assert bad_content["error"]["code"] == "invalid_media"
    empty_response = client.post(
        f"{BASE}/projects/{project['id']}/assets",
        headers=headers,
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert empty_response.status_code == 422 and empty_response.json()["error"]["code"] == "empty_upload"

    settings = get_settings()
    original_limit = settings.max_upload_bytes
    settings.max_upload_bytes = 50
    try:
        too_large = upload(client, owner, project["id"], media_fixtures["image"], expected=413)
        assert too_large["error"]["code"] == "file_too_large"
    finally:
        settings.max_upload_bytes = original_limit
    assert not list((OBJECT_ROOT / ".uploads").glob("*.part"))
    after_bad = client.get(f"{BASE}/assets?status=all&limit=100", headers=headers).json()
    assert after_bad["total"] == 4  # image, duplicate image, audio, video; rejected uploads left no rows

    with_path = upload(client, owner, project["id"], media_fixtures["image"], name="../../private/photo.png")
    assert with_path["asset"]["original_filename"] == "photo.png"
    assert ".." not in with_path["asset"]["object_key"] and "private" not in with_path["asset"]["object_key"]
    assert OBJECT_ROOT.resolve() in (OBJECT_ROOT / with_path["asset"]["object_key"]).resolve().parents

    filtered = client.get(f"{BASE}/assets?project_id={project['id']}&kind=video&status=active&search=video", headers=headers).json()
    assert filtered["total"] == 1 and filtered["items"][0]["id"] == video_asset["id"]
    archived = client.delete(f"{BASE}/assets/{audio['id']}", headers=headers)
    assert archived.status_code == 200 and archived.json()["status"] == "archived"
    assert client.get(f"{BASE}/assets/{audio['id']}/content", headers=headers).status_code == 200
    active_assets = client.get(f"{BASE}/assets?status=active&limit=100", headers=headers).json()
    assert audio["id"] not in {item["id"] for item in active_assets["items"]}
    assert client.post(f"{BASE}/assets/{audio['id']}/restore", headers=headers).json()["status"] == "active"

    renamed = client.patch(f"{BASE}/assets/{image['id']}", headers=headers, json={"name": "天空素材"})
    assert renamed.status_code == 200 and renamed.json()["name"] == "天空素材"
    assert client.post(
        f"{BASE}/projects/{project['id']}/assets",
        headers=auth_header(outsider),
        files={"file": ("x.png", image_bytes, "image/png")},
    ).status_code == 404


def test_asset_rbac_creator_scope_reviewer_operator_readonly(client: TestClient, register, media_fixtures) -> None:
    owner = register(tenant_name="素材权限租户")
    creator = add_member(client, owner, "creator")
    creator_two = add_member(client, owner, "creator")
    reviewer = add_member(client, owner, "reviewer")
    operator = add_member(client, owner, "operator")
    owner_project = project_for(client, owner, "Owner 素材项目")
    creator_project = client.post(f"{BASE}/projects", headers=auth_header(creator), json={"name": "Creator 素材项目"}).json()
    owner_asset = upload(client, owner, owner_project["id"], media_fixtures["image"])["asset"]
    creator_asset = upload(client, creator, creator_project["id"], media_fixtures["audio"])["asset"]

    assert client.get(f"{BASE}/assets/{creator_asset['id']}", headers=auth_header(creator)).status_code == 200
    assert client.get(f"{BASE}/assets/{owner_asset['id']}", headers=auth_header(creator)).status_code == 404
    assert client.get(f"{BASE}/assets/{creator_asset['id']}/content", headers=auth_header(creator_two)).status_code == 404
    creator_list = client.get(f"{BASE}/assets?status=all&limit=100", headers=auth_header(creator)).json()
    assert {item["id"] for item in creator_list["items"]} == {creator_asset["id"]}
    for member in (reviewer, operator):
        listing = client.get(f"{BASE}/assets?status=all&limit=100", headers=auth_header(member)).json()
        assert {owner_asset["id"], creator_asset["id"]}.issubset({item["id"] for item in listing["items"]})
        assert client.patch(f"{BASE}/assets/{creator_asset['id']}", headers=auth_header(member), json={"name": "no"}).status_code == 403
        assert client.delete(f"{BASE}/assets/{creator_asset['id']}", headers=auth_header(member)).status_code == 403
        denied = client.post(
            f"{BASE}/projects/{creator_project['id']}/assets",
            headers=auth_header(member),
            files={"file": ("x.png", media_fixtures["image"].read_bytes(), "image/png")},
        )
        assert denied.status_code in {403, 404}
    assert client.patch(f"{BASE}/assets/{creator_asset['id']}", headers=auth_header(creator), json={"name": "可改名"}).status_code == 200
    assert client.delete(f"{BASE}/assets/{creator_asset['id']}", headers=auth_header(creator)).status_code == 200
    assert client.post(f"{BASE}/assets/{creator_asset['id']}/restore", headers=auth_header(creator)).status_code == 403
    assert client.post(f"{BASE}/assets/{creator_asset['id']}/restore", headers=auth_header(owner)).status_code == 200


def test_rights_registration_revocation_status_history_and_rbac(client: TestClient, register, media_fixtures) -> None:
    from datetime import datetime, timedelta, timezone

    owner = register(tenant_name="授权租户")
    creator = add_member(client, owner, "creator")
    reviewer = add_member(client, owner, "reviewer")
    operator = add_member(client, owner, "operator")
    project = project_for(client, owner, "授权项目")
    asset = upload(client, owner, project["id"], media_fixtures["image"])["asset"]
    url = f"{BASE}/assets/{asset['id']}/authorizations"
    now = datetime.now(timezone.utc)
    base_payload = {
        "subject_type": "person",
        "subject_name": "出镜模特甲",
        "scopes": ["commercial_use", "edit", "publish"],
        "valid_from": (now - timedelta(hours=1)).isoformat(),
        "valid_until": (now + timedelta(days=30)).isoformat(),
        "evidence_ref": "vault://consent/person-a-2026.pdf",
        "notes": "仅用于本租户商业短视频",
    }
    created = client.post(url, headers=auth_header(reviewer), json=base_payload)
    assert created.status_code == 201, created.text
    active = created.json()
    assert active["status"] == "active" and active["record_status"] == "active"
    assert set(active["scopes"]) == {"commercial_use", "edit", "publish"}
    assert active["evidence_ref"].startswith("vault://")
    asset_now = client.get(f"{BASE}/assets/{asset['id']}", headers=auth_header(owner)).json()
    assert asset_now["active_authorization_count"] == 1 and asset_now["authorization_state"] == "authorized"

    pending = client.post(
        url, headers=auth_header(owner), json={**base_payload, "subject_type": "voice", "subject_name": "旁白音色乙",
                                                "valid_from": (now + timedelta(days=1)).isoformat(), "scopes": ["publish"]}
    ).json()
    assert pending["status"] == "pending"
    expired = client.post(
        url, headers=auth_header(owner), json={**base_payload, "subject_type": "asset", "subject_name": "旧素材",
                                                "valid_from": (now - timedelta(days=3)).isoformat(),
                                                "valid_until": (now - timedelta(hours=1)).isoformat(), "scopes": ["internal_review"]}
    ).json()
    assert expired["status"] == "expired"
    expiring = client.post(
        url, headers=auth_header(owner), json={**base_payload, "subject_name": "即将到期", "valid_until": (now + timedelta(days=2)).isoformat()}
    ).json()
    assert client.get(f"{BASE}/assets/{asset['id']}", headers=auth_header(owner)).json()["expiring_authorization_count"] == 1

    for member in (creator, operator):
        assert client.post(url, headers=auth_header(member), json=base_payload).status_code == 403
        assert client.post(f"{BASE}/authorizations/{active['id']}/revoke", headers=auth_header(member), json={"reason": "x"}).status_code == 403
    assert client.get(url, headers=auth_header(creator)).status_code == 404  # creator isn't in owner's project visibility
    assert client.get(url, headers=auth_header(reviewer)).status_code == 200
    assert len(client.get(url, headers=auth_header(reviewer)).json()) == 4

    invalid_scope = client.post(url, headers=auth_header(owner), json={**base_payload, "scopes": ["public_domain"]})
    assert invalid_scope.status_code == 422
    no_scopes = client.post(url, headers=auth_header(owner), json={**base_payload, "scopes": []})
    assert no_scopes.status_code == 422
    no_evidence = client.post(url, headers=auth_header(owner), json={**base_payload, "evidence_ref": "   "})
    assert no_evidence.status_code == 422 and no_evidence.json()["error"]["code"] == "authorization_evidence_required"
    bad_window = client.post(
        url, headers=auth_header(owner), json={**base_payload, "valid_from": now.isoformat(), "valid_until": now.isoformat()}
    )
    assert bad_window.status_code == 422 and bad_window.json()["error"]["code"] == "invalid_authorization_window"

    revoked = client.post(
        f"{BASE}/authorizations/{active['id']}/revoke", headers=auth_header(reviewer), json={"reason": "合作到期"}
    )
    assert revoked.status_code == 200
    revoked_body = revoked.json()
    assert revoked_body["status"] == "revoked" and revoked_body["record_status"] == "revoked"
    assert revoked_body["revoked_by"] == reviewer["user"]["id"] and revoked_body["revoke_reason"] == "合作到期"
    assert revoked_body["scopes"] == active["scopes"] and revoked_body["evidence_ref"] == active["evidence_ref"]
    again = client.post(f"{BASE}/authorizations/{active['id']}/revoke", headers=auth_header(reviewer), json={"reason": "重复"})
    assert again.status_code == 200 and again.json()["revoke_reason"] == "合作到期"
    with psycopg.connect(OWNER_DSN) as conn:
        events = conn.execute(
            "SELECT event_type FROM authorization_grant_events WHERE grant_id=%s ORDER BY occurred_at, id",
            (active["id"],),
        ).fetchall()
        assert [row[0] for row in events] == ["granted", "revoked"]
        event_id = conn.execute(
            "SELECT id FROM authorization_grant_events WHERE grant_id=%s LIMIT 1", (active["id"],)
        ).fetchone()[0]
        with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="append-only"):
            conn.execute("UPDATE authorization_grant_events SET event_type='revoked' WHERE id=%s", (event_id,))
        conn.rollback()
    assert assets_status(client, owner, asset["id"])["active_authorization_count"] == 1  # expiring grant only
    assert expiring["status"] == "active" and pending["status"] == "pending"
    assert client.delete(f"{BASE}/assets/{asset['id']}", headers=auth_header(owner)).status_code == 200
    blocked_new_grant = client.post(url, headers=auth_header(owner), json={**base_payload, "subject_name": "归档后新增"})
    assert blocked_new_grant.status_code == 409 and blocked_new_grant.json()["error"]["code"] == "asset_archived"
    assert len(client.get(url, headers=auth_header(owner)).json()) == 4


def assets_status(client: TestClient, session: dict, asset_id: str) -> dict:
    return client.get(f"{BASE}/assets/{asset_id}", headers=auth_header(session)).json()


def test_members_list_role_changes_disable_token_revocation_and_owner_guard(client: TestClient, register) -> None:
    owner = register(tenant_name="成员管理租户")
    admin = add_member(client, owner, "admin")
    creator = add_member(client, owner, "creator")
    reviewer = add_member(client, owner, "reviewer")
    owner_headers = auth_header(owner)
    admin_headers = auth_header(admin)

    listing = client.get(f"{BASE}/members", headers=owner_headers)
    assert listing.status_code == 200
    rows = {row["user_id"]: row for row in listing.json()}
    assert len(rows) == 4 and rows[owner["user"]["id"]]["role"] == "owner"
    owner_membership = rows[owner["user"]["id"]]["membership_id"]
    admin_membership = rows[admin["user"]["id"]]["membership_id"]
    creator_membership = rows[creator["user"]["id"]]["membership_id"]
    for member in (creator, reviewer):
        assert client.get(f"{BASE}/members", headers=auth_header(member)).status_code == 403
        assert client.patch(f"{BASE}/members/{creator_membership}", headers=auth_header(member), json={"role": "operator"}).status_code == 403
        assert client.delete(f"{BASE}/members/{creator_membership}", headers=auth_header(member)).status_code == 403

    assert client.patch(f"{BASE}/members/{owner_membership}", headers=owner_headers, json={"role": "admin"}).status_code == 409
    assert client.delete(f"{BASE}/members/{owner_membership}", headers=owner_headers).status_code == 409
    assert client.patch(f"{BASE}/members/{owner_membership}", headers=admin_headers, json={"role": "creator"}).status_code == 403
    assert client.delete(f"{BASE}/members/{owner_membership}", headers=admin_headers).status_code == 403
    changed_by_admin = client.patch(f"{BASE}/members/{creator_membership}", headers=admin_headers, json={"role": "operator"})
    assert changed_by_admin.status_code == 200 and changed_by_admin.json()["role"] == "operator"

    killed = client.delete(f"{BASE}/members/{creator_membership}", headers=admin_headers)
    assert killed.status_code == 200 and killed.json()["status"] == "disabled"
    denied_after_disable = client.get("/api/v1/auth/me", headers=auth_header(creator))
    assert denied_after_disable.status_code == 401
    refresh_after_disable = client.post("/api/v1/auth/refresh", json={"refresh_token": creator["refresh_token"]})
    assert refresh_after_disable.status_code == 401
    assert client.delete(f"{BASE}/members/{creator_membership}", headers=admin_headers).status_code == 200

    promoted = client.patch(f"{BASE}/members/{admin_membership}", headers=owner_headers, json={"role": "owner"})
    assert promoted.status_code == 200 and promoted.json()["role"] == "owner"
    # DB-backed AuthContext sees the new Owner role immediately even with the existing access token.
    new_owner_headers = admin_headers
    assert client.get(f"{BASE}/members", headers=new_owner_headers).status_code == 200
    demoted = client.patch(f"{BASE}/members/{owner_membership}", headers=new_owner_headers, json={"role": "reviewer"})
    assert demoted.status_code == 200 and demoted.json()["role"] == "reviewer"
    assert client.patch(f"{BASE}/members/{admin_membership}", headers=new_owner_headers, json={"role": "admin"}).status_code == 409
    owner_after = client.get(f"{BASE}/members", headers=new_owner_headers).json()
    active_owners = [row for row in owner_after if row["role"] == "owner" and row["status"] == "active"]
    assert len(active_owners) == 1 and active_owners[0]["user_id"] == admin["user"]["id"]
    assert client.get(f"{BASE}/members", headers=owner_headers).status_code == 403


def test_m1_postgres_rls_and_append_only_events_for_new_tables(client: TestClient, register, media_fixtures) -> None:
    from datetime import datetime, timedelta, timezone

    seeded = []
    for label in ("RLS 甲", "RLS 乙"):
        session = register(tenant_name=label)
        headers = auth_header(session)
        project = project_for(client, session, f"{label} 项目")
        video = client.post(f"{BASE}/projects/{project['id']}/videos", headers=headers, json={"title": "视频"}).json()
        asset = upload(client, session, project["id"], media_fixtures["audio"], video_id=video["id"])["asset"]
        grant = client.post(
            f"{BASE}/assets/{asset['id']}/authorizations",
            headers=headers,
            json={
                "subject_type": "voice", "subject_name": "配音师", "scopes": ["edit", "publish"],
                "valid_from": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
                "evidence_ref": "vault://consent/rls",
            },
        )
        assert grant.status_code == 201, grant.text
        seeded.append((session["active_tenant_id"], project, asset))
    tables = [
        "workspace_projects", "workspace_videos", "workspace_assets",
        "authorization_grants", "authorization_grant_events",
    ]
    with psycopg.connect(APP_DSN) as conn:
        for table in tables:
            assert conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("UPDATE authorization_grant_events SET event_type='revoked'")
        conn.rollback()
    for own_id, other_id in ((seeded[0][0], seeded[1][0]), (seeded[1][0], seeded[0][0])):
        with psycopg.connect(APP_DSN) as conn:
            conn.execute("SELECT set_config('app.tenant_id', %s, true)", (own_id,))
            for table in tables:
                rows = conn.execute(f"SELECT tenant_id::text FROM {table}").fetchall()
                assert rows and {row[0] for row in rows} == {own_id}
            assert conn.execute("SELECT count(*) FROM workspace_projects WHERE tenant_id=%s", (other_id,)).fetchone()[0] == 0
            assert conn.execute("DELETE FROM workspace_assets WHERE tenant_id=%s", (other_id,)).rowcount == 0
            assert conn.execute(
                "UPDATE authorization_grants SET notes='tamper' WHERE tenant_id=%s", (other_id,)
            ).rowcount == 0
    with psycopg.connect(OWNER_DSN) as conn:
        for table in tables:
            flags = conn.execute("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname=%s", (table,)).fetchone()
            assert flags == (True, True), f"{table}: {flags}"
        event_id = conn.execute("SELECT id FROM authorization_grant_events LIMIT 1").fetchone()[0]
        for statement in ("UPDATE authorization_grant_events SET event_type='revoked' WHERE id=%s", "DELETE FROM authorization_grant_events WHERE id=%s"):
            with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="append-only"):
                conn.execute(statement, (event_id,))
            conn.rollback()
