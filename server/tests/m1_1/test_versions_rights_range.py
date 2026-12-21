from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from conftest import add_member, auth_header

BASE = "/api/v1/workspace"
OWNER_DSN = "postgresql://cloudcut_owner@127.0.0.1:55432/cloudcut_test"


def project_for(client: TestClient, session: dict, name: str = "M1.1 项目") -> dict:
    response = client.post(f"{BASE}/projects", headers=auth_header(session), json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()


def upload_new(
    client: TestClient, session: dict, asset_id: str, path: Path, *, name: str | None = None, expected: int = 201
) -> dict:
    data = {"name": name} if name is not None else {}
    response = client.post(
        f"{BASE}/assets/{asset_id}/versions", headers=auth_header(session),
        files={"file": (path.name, path.read_bytes(), "image/png" if path.suffix == ".png" else "application/octet-stream")},
        data=data,
    )
    assert response.status_code == expected, response.text
    return response.json()


def upload_asset(client: TestClient, session: dict, project_id: str, path: Path, *, name: str | None = None) -> dict:
    response = client.post(
        f"{BASE}/projects/{project_id}/assets", headers=auth_header(session),
        files={"file": (path.name, path.read_bytes(), "application/octet-stream")},
        data={"name": name} if name else {},
    )
    assert response.status_code == 201, response.text
    return response.json()["asset"]


def grant_payload(**overrides) -> dict:
    now = datetime.now(timezone.utc)
    payload = {
        "subject_type": "person", "subject_name": "授权主体",
        "scopes": ["internal_review", "commercial_use", "edit", "publish"],
        "valid_from": (now - timedelta(hours=1)).isoformat(),
        "valid_until": (now + timedelta(days=10)).isoformat(),
        "evidence_ref": "vault://m11/version-consent.pdf", "notes": "版本级授权",
    }
    payload.update(overrides)
    return payload


def test_versions_are_immutable_version_bound_rights_and_rollback(client: TestClient, register, media_fixtures) -> None:
    owner = register(tenant_name="版本授权租户")
    headers = auth_header(owner)
    project = project_for(client, owner)
    image_path = media_fixtures["image"]
    red_path = media_fixtures["image_red"]
    asset = upload_asset(client, owner, project["id"], image_path, name="原始图片")
    asset_id = asset["id"]
    assert asset["current_version_number"] == 1 and asset["version"] == 1
    first_version_id = asset["current_version_id"]
    assert first_version_id
    old_bytes = image_path.read_bytes()
    new_bytes = red_path.read_bytes()
    assert old_bytes != new_bytes

    first_grant = client.post(f"{BASE}/assets/{asset_id}/authorizations", headers=headers, json=grant_payload())
    assert first_grant.status_code == 201, first_grant.text
    assert first_grant.json()["asset_version_id"] == first_version_id
    assert first_grant.json()["version_number"] == 1
    assert first_grant.json()["status"] == "active"

    created = upload_new(client, owner, asset_id, red_path, name="红色第二版")
    assert created["deduplicated"] is False
    updated, second = created["asset"], created["version"]
    second_version_id = second["id"]
    assert second["version_number"] == 2 and second["is_current"] is True
    assert second["name"] == "红色第二版" and second["sha256"] == hashlib.sha256(new_bytes).hexdigest()
    assert second["media_metadata"]["width"] == 80 and second["media_metadata"]["height"] == 60
    assert second["active_authorization_count"] == 0 and second["authorization_state"] == "none"
    assert updated["current_version_id"] == second_version_id and updated["current_version_number"] == 2
    assert updated["sha256"] == second["sha256"] and updated["version"] == 2
    assert updated["active_authorization_count"] == 0 and updated["authorization_state"] == "none"

    versions = client.get(f"{BASE}/assets/{asset_id}/versions?limit=20", headers=headers).json()
    assert versions["total"] == 2 and [v["version_number"] for v in versions["items"]] == [2, 1]
    v1, v2 = versions["items"][1], versions["items"][0]
    assert v1["id"] == first_version_id and v1["is_current"] is False
    assert v1["sha256"] == hashlib.sha256(old_bytes).hexdigest() and v1["active_authorization_count"] == 1
    assert v1["media_metadata"]["width"] == 64 and v2["is_current"] is True
    page = client.get(f"{BASE}/assets/{asset_id}/versions?limit=1&offset=1", headers=headers).json()
    assert page["total"] == 2 and len(page["items"]) == 1 and page["items"][0]["id"] == first_version_id

    # Defaults follow the current version; old version content and rights remain addressable.
    assert client.get(f"{BASE}/assets/{asset_id}/content", headers=headers).content == new_bytes
    old_content = client.get(f"{BASE}/assets/{asset_id}/content?version_id={first_version_id}", headers=headers)
    assert old_content.status_code == 200 and old_content.content == old_bytes
    assert client.get(f"{BASE}/assets/{asset_id}/authorizations", headers=headers).json() == []
    old_grants = client.get(f"{BASE}/assets/{asset_id}/authorizations?version_id={first_version_id}", headers=headers).json()
    assert len(old_grants) == 1 and old_grants[0]["id"] == first_grant.json()["id"]
    assert old_grants[0]["asset_version_id"] == first_version_id and old_grants[0]["version_number"] == 1

    v2_grant = client.post(
        f"{BASE}/assets/{asset_id}/authorizations", headers=headers,
        json=grant_payload(subject_name="第二版模特", evidence_ref="vault://m11/v2.pdf", asset_version_id=second_version_id),
    )
    assert v2_grant.status_code == 201, v2_grant.text
    assert v2_grant.json()["asset_version_id"] == second_version_id and v2_grant.json()["version_number"] == 2
    assert client.get(f"{BASE}/assets/{asset_id}", headers=headers).json()["active_authorization_count"] == 1

    activated_old = client.post(f"{BASE}/assets/{asset_id}/versions/{first_version_id}/activate", headers=headers)
    assert activated_old.status_code == 200, activated_old.text
    old_asset = activated_old.json()
    assert old_asset["current_version_id"] == first_version_id and old_asset["current_version_number"] == 1
    assert old_asset["sha256"] == hashlib.sha256(old_bytes).hexdigest()
    assert old_asset["size_bytes"] == len(old_bytes) and old_asset["media_metadata"]["width"] == 64
    assert old_asset["active_authorization_count"] == 1 and old_asset["authorization_state"] == "authorized"
    assert old_asset["version"] == 3
    assert client.get(f"{BASE}/assets/{asset_id}/content", headers=headers).content == old_bytes
    assert [g["id"] for g in client.get(f"{BASE}/assets/{asset_id}/authorizations", headers=headers).json()] == [first_grant.json()["id"]]
    assert [g["id"] for g in client.get(f"{BASE}/assets/{asset_id}/authorizations?version_id={second_version_id}", headers=headers).json()] == [v2_grant.json()["id"]]
    idem = client.post(f"{BASE}/assets/{asset_id}/versions/{first_version_id}/activate", headers=headers).json()
    assert idem["version"] == 3

    activated_new = client.post(f"{BASE}/assets/{asset_id}/versions/{second_version_id}/activate", headers=headers)
    assert activated_new.status_code == 200
    assert activated_new.json()["sha256"] == hashlib.sha256(new_bytes).hexdigest()
    assert activated_new.json()["active_authorization_count"] == 1
    revoked = client.post(f"{BASE}/authorizations/{v2_grant.json()['id']}/revoke", headers=headers, json={"reason": "v2 到期"})
    assert revoked.status_code == 200 and revoked.json()["status"] == "revoked" and revoked.json()["version_number"] == 2
    assert client.get(f"{BASE}/assets/{asset_id}", headers=headers).json()["active_authorization_count"] == 0
    assert client.get(f"{BASE}/assets/{asset_id}/authorizations?version_id={first_version_id}", headers=headers).json()[0]["status"] == "active"

    # Version response shapes for a bad grant target and missing asset/version.
    bad_grant = client.post(f"{BASE}/assets/{asset_id}/authorizations", headers=headers,
                            json=grant_payload(asset_version_id="missing-version"))
    assert bad_grant.status_code == 404 and bad_grant.json()["error"]["code"] == "asset_version_not_found"
    assert client.get(f"{BASE}/assets/{asset_id}/content?version_id=missing-version", headers=headers).status_code == 404
    assert client.get(f"{BASE}/assets/{asset_id}/authorizations?version_id=missing-version", headers=headers).status_code == 404
    assert client.post(f"{BASE}/assets/{asset_id}/versions/missing-version/activate", headers=headers).status_code == 404

    # The historical version is physically and logically immutable, even for the migration owner.
    with psycopg.connect(OWNER_DSN) as conn:
        with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="immutable"):
            conn.execute("UPDATE workspace_asset_versions SET sha256='tampered' WHERE id=%s", (first_version_id,))
        conn.rollback()
        with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="immutable"):
            conn.execute("DELETE FROM workspace_asset_versions WHERE id=%s", (first_version_id,))
        conn.rollback()
        events = [r[0] for r in conn.execute(
            "SELECT event_type FROM outbox_events WHERE aggregate_id=%s ORDER BY occurred_at, id", (asset_id,)
        ).fetchall()]
        assert events.count("AssetUploaded") == 1
        assert events.count("AssetVersionUploaded") == 1
        assert events.count("AssetVersionActivated") == 2
        rows = conn.execute(
            "SELECT v.version_number, g.asset_version_id FROM authorization_grants g "
            "JOIN workspace_asset_versions v ON v.id = g.asset_version_id "
            "WHERE g.asset_id=%s ORDER BY g.created_at", (asset_id,)
        ).fetchall()
        assert rows == [(1, first_version_id), (2, second_version_id)]


def test_version_validation_archive_rbac_and_cross_tenant(client: TestClient, register, media_fixtures) -> None:
    owner = register(tenant_name="版本权限租户")
    creator = add_member(client, owner, "creator")
    reviewer = add_member(client, owner, "reviewer")
    operator = add_member(client, owner, "operator")
    outsider = register(tenant_name="版本外围租户")
    owner_project = project_for(client, owner, "Owner 项目")
    creator_project = client.post(f"{BASE}/projects", headers=auth_header(creator), json={"name": "Creator 项目"}).json()
    owner_asset = upload_asset(client, owner, owner_project["id"], media_fixtures["image"], name="Owner 图片")
    creator_asset = upload_asset(client, creator, creator_project["id"], media_fixtures["audio"], name="Creator 音频")
    owner_url = f"{BASE}/assets/{owner_asset['id']}/versions"

    # Kind must stay the same and a fake extension payload is rejected without creating a version.
    mismatch = upload_new(client, owner, owner_asset["id"], media_fixtures["audio"], expected=422)
    assert mismatch["error"]["code"] == "version_kind_mismatch"
    fake = client.post(
        owner_url, headers=auth_header(owner),
        files={"file": ("fake.png", media_fixtures["audio"].read_bytes(), "image/png")},
    )
    assert fake.status_code == 422 and fake.json()["error"]["code"] == "invalid_media"
    assert client.get(owner_url, headers=auth_header(owner)).json()["total"] == 1

    # Archive blocks both new versions and activation; existing versions remain readable.
    assert client.delete(f"{BASE}/assets/{owner_asset['id']}", headers=auth_header(owner)).status_code == 200
    archived_upload = upload_new(client, owner, owner_asset["id"], media_fixtures["image_red"], expected=409)
    assert archived_upload["error"]["code"] == "asset_or_project_archived"
    archived_activate = client.post(
        f"{BASE}/assets/{owner_asset['id']}/versions/{owner_asset['current_version_id']}/activate", headers=auth_header(owner)
    )
    assert archived_activate.status_code == 409
    assert client.get(f"{BASE}/assets/{owner_asset['id']}/versions", headers=auth_header(owner)).status_code == 200
    assert client.get(f"{BASE}/assets/{owner_asset['id']}/content", headers=auth_header(owner)).status_code == 200
    assert client.post(f"{BASE}/assets/{owner_asset['id']}/restore", headers=auth_header(owner)).status_code == 200

    for member in (reviewer, operator):
        denied = upload_new(client, member, owner_asset["id"], media_fixtures["image_red"], expected=403)
        assert denied["error"]["code"] == "asset_write_forbidden"
        denied_activate = client.post(
            f"{BASE}/assets/{owner_asset['id']}/versions/{owner_asset['current_version_id']}/activate", headers=auth_header(member)
        )
        assert denied_activate.status_code == 403
        assert client.get(f"{BASE}/assets/{owner_asset['id']}/versions", headers=auth_header(member)).status_code == 200
    assert upload_new(client, outsider, owner_asset["id"], media_fixtures["image_red"], expected=404)["error"]["code"] == "asset_not_found"
    assert client.get(f"{BASE}/assets/{owner_asset['id']}/versions", headers=auth_header(outsider)).status_code == 404
    assert client.get(f"{BASE}/assets/{owner_asset['id']}/content?version_id={owner_asset['current_version_id']}", headers=auth_header(outsider)).status_code == 404

    # Creator can version their own asset, while another Creator cannot even discover it.
    creator_red = upload_new(client, creator, creator_asset["id"], media_fixtures["image_red"], expected=422)
    assert creator_red["error"]["code"] == "version_kind_mismatch"
    # The audio asset uses audio fixture again under a different valid filename to prove allowed own-version upload.
    own_new = upload_new(client, creator, creator_asset["id"], media_fixtures["audio"], name="同一音频第二版", expected=201)
    assert own_new["version"]["version_number"] == 2 and own_new["deduplicated"] is True
    assert own_new["asset"]["current_version_number"] == 2


def test_http_range_head_etag_versions_auth_and_cross_tenant(client: TestClient, register, media_fixtures) -> None:
    owner = register(tenant_name="Range 租户")
    outsider = register(tenant_name="Range 外部租户")
    headers = auth_header(owner)
    project = project_for(client, owner, "Range 项目")
    asset = upload_asset(client, owner, project["id"], media_fixtures["image"])
    asset_id = asset["id"]
    first_version = asset["current_version_id"]
    old_bytes = media_fixtures["image"].read_bytes()
    url = f"{BASE}/assets/{asset_id}/content"
    old_sha = hashlib.sha256(old_bytes).hexdigest()

    full = client.get(url, headers=headers)
    assert full.status_code == 200 and full.content == old_bytes and len(old_bytes) == asset["size_bytes"]
    assert full.headers["accept-ranges"] == "bytes"
    assert full.headers["etag"] == f'"{old_sha}"'
    assert int(full.headers["content-length"]) == len(old_bytes)
    assert full.headers["content-type"].startswith("image/png")
    assert full.headers["content-disposition"].startswith("inline;")
    assert full.headers["x-content-type-options"] == "nosniff"

    head = client.head(url, headers=headers)
    assert head.status_code == 200 and head.content == b""
    assert int(head.headers["content-length"]) == len(old_bytes) and head.headers["etag"] == f'"{old_sha}"'

    def ranged(value: str, expected_status: int = 206) -> dict:
        response = client.get(url, headers={**headers, "Range": value})
        assert response.status_code == expected_status, response.text
        return response

    total = len(old_bytes)
    first = ranged("bytes=0-9")
    assert first.content == old_bytes[:10] and first.headers["content-range"] == f"bytes 0-9/{total}"
    assert int(first.headers["content-length"]) == 10
    middle = ranged("bytes=10-19")
    assert middle.content == old_bytes[10:20] and middle.headers["content-range"] == f"bytes 10-19/{total}"
    open_tail = ranged(f"bytes={total - 5}-")
    assert open_tail.content == old_bytes[-5:] and open_tail.headers["content-range"] == f"bytes {total - 5}-{total - 1}/{total}"
    suffix = ranged("bytes=-8")
    assert suffix.content == old_bytes[-8:] and suffix.headers["content-range"] == f"bytes {total - 8}-{total - 1}/{total}"
    last = ranged(f"bytes={total - 1}-{total - 1}")
    assert last.content == old_bytes[-1:] and int(last.headers["content-length"]) == 1
    clamped = ranged(f"bytes=5-{total + 1000}")
    assert clamped.content == old_bytes[5:] and clamped.headers["content-range"] == f"bytes 5-{total - 1}/{total}"
    range_head = client.head(url, headers={**headers, "Range": "bytes=0-9"})
    assert range_head.status_code == 206 and range_head.content == b""
    assert int(range_head.headers["content-length"]) == 10 and range_head.headers["content-range"] == f"bytes 0-9/{total}"
    ranged(f"bytes={total}-{total + 1}", 416)
    ranged(f"bytes=-0", 416)
    ranged("bytes=20-10", 416)
    ranged("bytes=0-1,3-4", 416)
    ranged("items=0-1", 416)
    ranged("bytes=abc", 416)
    invalid = ranged(f"bytes={total}-", 416)
    assert invalid.headers["content-range"] == f"bytes */{total}" and invalid.headers["accept-ranges"] == "bytes"

    assert client.get(url).status_code == 401
    assert client.head(url).status_code == 401
    assert client.get(url, headers=auth_header(outsider)).status_code == 404
    assert client.get(url, headers={**auth_header(outsider), "Range": "bytes=0-9"}).status_code == 404

    # A new current version changes the default ETag/content; the old version stays byte-addressable.
    new_version = upload_new(client, owner, asset_id, media_fixtures["image_red"], name="Range 第二版")
    new_bytes = media_fixtures["image_red"].read_bytes()
    new_sha = hashlib.sha256(new_bytes).hexdigest()
    current = client.get(url, headers={**headers, "Range": "bytes=0-7"})
    assert current.status_code == 206 and current.content == new_bytes[:8]
    assert current.headers["etag"] == f'"{new_sha}"' and current.headers["content-range"] == f"bytes 0-7/{len(new_bytes)}"
    old_range = client.get(f"{url}?version_id={first_version}", headers={**headers, "Range": "bytes=-8"})
    assert old_range.status_code == 206 and old_range.content == old_bytes[-8:] and old_range.headers["etag"] == f'"{old_sha}"'
    assert new_version["version"]["sha256"] == new_sha
