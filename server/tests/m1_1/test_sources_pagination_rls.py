from __future__ import annotations

from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from conftest import add_member, auth_header

BASE = "/api/v1/workspace"
APP_DSN = "postgresql://cloudcut_app:cloudcut_local_dev@127.0.0.1:55432/cloudcut_test"


def make_project(client: TestClient, session: dict, name: str) -> dict:
    response = client.post(f"{BASE}/projects", headers=auth_header(session), json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()


def make_video(client: TestClient, session: dict, project_id: str, title: str) -> dict:
    response = client.post(f"{BASE}/projects/{project_id}/videos", headers=auth_header(session), json={"title": title})
    assert response.status_code == 201, response.text
    return response.json()


def make_asset(client: TestClient, session: dict, project_id: str, path: Path, name: str | None = None) -> dict:
    response = client.post(
        f"{BASE}/projects/{project_id}/assets", headers=auth_header(session),
        files={"file": (path.name, path.read_bytes(), "application/octet-stream")},
        data={"name": name} if name else {},
    )
    assert response.status_code == 201, response.text
    return response.json()["asset"]


def add_source(client: TestClient, session: dict, video_id: str, payload: dict, expected: int = 201) -> dict:
    response = client.post(f"{BASE}/videos/{video_id}/sources", headers=auth_header(session), json=payload)
    assert response.status_code == expected, response.text
    return response.json()


def test_video_sources_crud_roles_version_pin_order_rbac_and_archive(client: TestClient, register, media_fixtures) -> None:
    owner = register(tenant_name="来源权限租户")
    creator = add_member(client, owner, "creator")
    creator_two = add_member(client, owner, "creator")
    reviewer = add_member(client, owner, "reviewer")
    operator = add_member(client, owner, "operator")
    outsider = register(tenant_name="来源外部租户")
    project = make_project(client, owner, "来源项目")
    video1 = make_video(client, owner, project["id"], "视频一")
    video2 = make_video(client, owner, project["id"], "视频二")
    image = make_asset(client, owner, project["id"], media_fixtures["image"], "画面图片")
    audio = make_asset(client, owner, project["id"], media_fixtures["audio"], "配音音频")
    video_asset = make_asset(client, owner, project["id"], media_fixtures["video"], "参考视频")
    image_v1 = image["current_version_id"]
    audio_v1 = audio["current_version_id"]
    video_v1 = video_asset["current_version_id"]

    visual = add_source(client, owner, video1["id"], {"asset_id": image["id"], "role": "visual"})
    assert visual["sort_order"] == 0 and visual["version_number"] == 1 and visual["asset_version_id"] == image_v1
    assert visual["asset_name"] == "画面图片" and visual["kind"] == "image"
    voice = add_source(client, owner, video1["id"], {"asset_id": audio["id"], "role": "voiceover"})
    assert voice["sort_order"] == 1 and voice["asset_version_id"] == audio_v1
    music = add_source(client, owner, video1["id"], {"asset_id": audio["id"], "role": "music"})
    assert music["sort_order"] == 2 and music["asset_id"] == audio["id"] and music["role"] == "music"
    reference = add_source(client, owner, video1["id"], {"asset_id": video_asset["id"], "role": "reference", "asset_version_id": video_v1})
    assert reference["sort_order"] == 3
    # One asset can be used by multiple videos, and a caller may insert at an explicit position.
    second_use = add_source(client, owner, video2["id"], {"asset_id": image["id"], "role": "visual"})
    assert second_use["video_id"] == video2["id"] and second_use["asset_version_id"] == image_v1
    inserted = add_source(client, owner, video1["id"], {"asset_id": video_asset["id"], "role": "visual", "sort_order": 1})
    assert inserted["sort_order"] == 1
    listing = client.get(f"{BASE}/videos/{video1['id']}/sources?limit=20", headers=auth_header(owner)).json()
    assert listing["total"] == 5 and [row["sort_order"] for row in listing["items"]] == [0, 1, 2, 3, 4]
    assert [row["id"] for row in listing["items"][1:4]] == [inserted["id"], voice["id"], music["id"]]

    duplicate = add_source(client, owner, video1["id"], {"asset_id": image["id"], "role": "visual"}, 409)
    assert duplicate["error"]["code"] == "video_source_duplicate"
    wrong_kind = add_source(client, owner, video1["id"], {"asset_id": audio["id"], "role": "visual"}, 422)
    assert wrong_kind["error"]["code"] == "source_role_kind_mismatch"
    wrong_role = add_source(client, owner, video1["id"], {"asset_id": image["id"], "role": "director"}, 422)
    assert wrong_role["error"]["code"] == "validation_error" or wrong_role["error"]["code"].startswith("http_")
    missing = add_source(client, owner, video1["id"], {"asset_id": "missing", "role": "visual"}, 404)
    assert missing["error"]["code"] == "asset_not_found"
    assert add_source(client, owner, video1["id"], {"asset_id": image["id"], "role": "visual", "sort_order": -1}, 422)

    # Version pin survives a new asset version; a source can be explicitly repinned to that version.
    new_audio_version = client.post(
        f"{BASE}/assets/{audio['id']}/versions", headers=auth_header(owner),
        files={"file": ("audio.wav", media_fixtures["audio"].read_bytes(), "audio/wav")},
        data={"name": "配音音频第二版"},
    )
    assert new_audio_version.status_code == 201, new_audio_version.text
    audio_v2 = new_audio_version.json()["version"]["id"]
    after_upload = client.get(f"{BASE}/videos/{video1['id']}/sources?limit=20", headers=auth_header(owner)).json()
    pinned = next(row for row in after_upload["items"] if row["id"] == voice["id"])
    assert pinned["asset_version_id"] == audio_v1 and pinned["version_number"] == 1
    dup_update = client.patch(f"{BASE}/video-sources/{voice['id']}", headers=auth_header(owner), json={"role": "music"})
    assert dup_update.status_code == 409 and dup_update.json()["error"]["code"] == "video_source_duplicate"
    repinned = client.patch(
        f"{BASE}/video-sources/{voice['id']}", headers=auth_header(owner),
        json={"role": "voiceover", "asset_version_id": audio_v2},
    )
    assert repinned.status_code == 200, repinned.text
    assert repinned.json()["asset_version_id"] == audio_v2 and repinned.json()["version_number"] == 2
    wrong_version = client.patch(
        f"{BASE}/video-sources/{voice['id']}", headers=auth_header(owner), json={"asset_version_id": image_v1}
    )
    assert wrong_version.status_code == 404 and wrong_version.json()["error"]["code"] == "asset_version_not_found"
    music_v2 = client.patch(f"{BASE}/video-sources/{voice['id']}", headers=auth_header(owner), json={"role": "music"})
    assert music_v2.status_code == 200 and music_v2.json()["role"] == "music" and music_v2.json()["version_number"] == 2
    back_voice = client.patch(
        f"{BASE}/video-sources/{voice['id']}", headers=auth_header(owner),
        json={"role": "voiceover", "asset_version_id": audio_v1, "sort_order": 2},
    )
    assert back_voice.status_code == 200 and back_voice.json()["version_number"] == 1 and back_voice.json()["sort_order"] == 2

    # Full-permutation reorder, then deletion with contiguous re-numbering.
    before = client.get(f"{BASE}/videos/{video1['id']}/sources?limit=20", headers=auth_header(owner)).json()["items"]
    reverse_ids = [row["id"] for row in reversed(before)]
    reordered = client.post(
        f"{BASE}/videos/{video1['id']}/sources/reorder", headers=auth_header(owner), json={"source_ids": reverse_ids}
    )
    assert reordered.status_code == 200, reordered.text
    assert [row["id"] for row in reordered.json()] == reverse_ids
    assert [row["sort_order"] for row in reordered.json()] == list(range(len(before)))
    listed = client.get(f"{BASE}/videos/{video1['id']}/sources?limit=20", headers=auth_header(owner)).json()["items"]
    assert [row["id"] for row in listed] == reverse_ids
    incomplete = client.post(
        f"{BASE}/videos/{video1['id']}/sources/reorder", headers=auth_header(owner), json={"source_ids": reverse_ids[:-1]}
    )
    assert incomplete.status_code == 409 and incomplete.json()["error"]["code"] == "source_order_mismatch"
    duplicated = client.post(
        f"{BASE}/videos/{video1['id']}/sources/reorder", headers=auth_header(owner), json={"source_ids": [reverse_ids[0]] * len(reverse_ids)}
    )
    assert duplicated.status_code == 409
    assert client.post(f"{BASE}/videos/{video1['id']}/sources/reorder", headers=auth_header(owner), json={"source_ids": ["foreign"] + reverse_ids[1:]}).status_code == 409
    removed_id = reverse_ids[1]
    removed = client.delete(f"{BASE}/video-sources/{removed_id}", headers=auth_header(owner))
    assert removed.status_code == 200 and removed.json()["removed"] is True
    after_delete = client.get(f"{BASE}/videos/{video1['id']}/sources?limit=20", headers=auth_header(owner)).json()
    assert after_delete["total"] == 4 and removed_id not in {r["id"] for r in after_delete["items"]}
    assert [row["sort_order"] for row in after_delete["items"]] == [0, 1, 2, 3]
    # Removing a source never removes the asset, its versions or the other video's use.
    assert client.get(f"{BASE}/assets/{audio['id']}", headers=auth_header(owner)).status_code == 200
    assert client.get(f"{BASE}/assets/{audio['id']}/versions", headers=auth_header(owner)).json()["total"] == 2
    assert client.get(f"{BASE}/videos/{video2['id']}/sources", headers=auth_header(owner)).json()["total"] == 1

    # Read roles can list; writes are forbidden. Cross-tenant/other Creator see nothing.
    for member in (reviewer, operator):
        assert client.get(f"{BASE}/videos/{video1['id']}/sources", headers=auth_header(member)).status_code == 200
        denied = add_source(client, member, video1["id"], {"asset_id": image["id"], "role": "reference"}, 403)
        assert denied["error"]["code"] == "source_write_forbidden"
        assert client.patch(f"{BASE}/video-sources/{visual['id']}", headers=auth_header(member), json={"role": "reference"}).status_code == 403
        assert client.delete(f"{BASE}/video-sources/{visual['id']}", headers=auth_header(member)).status_code == 403
        assert client.post(f"{BASE}/videos/{video1['id']}/sources/reorder", headers=auth_header(owner), json={"source_ids": []}).status_code == 409
    assert client.get(f"{BASE}/videos/{video1['id']}/sources", headers=auth_header(outsider)).status_code == 404
    assert add_source(client, outsider, video1["id"], {"asset_id": image["id"], "role": "visual"}, 404)["error"]["code"] == "video_not_found"
    assert client.patch(f"{BASE}/video-sources/{visual['id']}", headers=auth_header(outsider), json={"role": "reference"}).status_code == 404
    assert client.delete(f"{BASE}/video-sources/{visual['id']}", headers=auth_header(outsider)).status_code == 404
    assert client.get(f"{BASE}/videos/{video1['id']}/sources", headers=auth_header(creator_two)).status_code == 404

    # Creator owns their project and asset: can manage its sources, but cannot pull the owner's hidden asset.
    creator_project = make_project(client, creator, "Creator 来源项目")
    creator_video = make_video(client, creator, creator_project["id"], "Creator 视频")
    creator_audio = make_asset(client, creator, creator_project["id"], media_fixtures["audio"], "自己的音频")
    own_source = add_source(client, creator, creator_video["id"], {"asset_id": creator_audio["id"], "role": "voiceover"})
    assert own_source["version_number"] == 1
    hidden_asset = add_source(client, creator, creator_video["id"], {"asset_id": image["id"], "role": "visual"}, 404)
    assert hidden_asset["error"]["code"] == "asset_not_found"
    # Owner/Admin can manage any tenant video and link a Creator-visible asset.
    owner_manages = add_source(client, owner, creator_video["id"], {"asset_id": creator_audio["id"], "role": "music"})
    assert owner_manages["sort_order"] == 1
    assert client.delete(f"{BASE}/videos/{creator_video['id']}", headers=auth_header(creator)).status_code == 200
    archived = add_source(client, creator, creator_video["id"], {"asset_id": creator_audio["id"], "role": "reference"}, 409)
    assert archived["error"]["code"] == "video_or_project_archived"
    assert client.patch(f"{BASE}/video-sources/{own_source['id']}", headers=auth_header(creator), json={"role": "music"}).status_code == 409
    assert client.delete(f"{BASE}/video-sources/{own_source['id']}", headers=auth_header(creator)).status_code == 409
    assert client.post(f"{BASE}/videos/{creator_video['id']}/sources/reorder", headers=auth_header(creator), json={"source_ids": [own_source["id"], owner_manages["id"]]}).status_code == 409


def test_m11_postgres_rls_roles_and_immutable_versions(client: TestClient, register, media_fixtures) -> None:
    seeded = []
    for label in ("M11 RLS 甲", "M11 RLS 乙"):
        session = register(tenant_name=label)
        project = make_project(client, session, f"{label} 项目")
        video = make_video(client, session, project["id"], "视频")
        asset = make_asset(client, session, project["id"], media_fixtures["image"], "图片")
        source = add_source(client, session, video["id"], {"asset_id": asset["id"], "role": "visual"})
        grant = client.post(
            f"{BASE}/assets/{asset['id']}/authorizations", headers=auth_header(session),
            json={"subject_type": "asset", "subject_name": "版权方", "scopes": ["edit"],
                  "valid_from": "2026-12-21T00:00:00Z", "evidence_ref": "vault://rls/version"},
        )
        assert grant.status_code == 201
        seeded.append((session["active_tenant_id"], asset["id"], video["id"], source["id"]))

    tables = ("workspace_asset_versions", "video_sources")
    with psycopg.connect(APP_DSN) as conn:
        for table in tables:
            assert conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("UPDATE workspace_asset_versions SET name='tamper'")
        conn.rollback()
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("DELETE FROM workspace_asset_versions")
        conn.rollback()
    for own_id, other_id, _asset_id, _video_id, _source_id in [
        (seeded[0][0], seeded[1][0], seeded[0][1], seeded[0][2], seeded[0][3]),
        (seeded[1][0], seeded[0][0], seeded[1][1], seeded[1][2], seeded[1][3]),
    ]:
        with psycopg.connect(APP_DSN) as conn:
            conn.execute("SELECT set_config('app.tenant_id', %s, true)", (own_id,))
            for table in tables:
                rows = conn.execute(f"SELECT tenant_id::text FROM {table}").fetchall()
                assert rows and {row[0] for row in rows} == {own_id}
            assert conn.execute("SELECT count(*) FROM workspace_asset_versions WHERE tenant_id=%s", (other_id,)).fetchone()[0] == 0
            assert conn.execute("DELETE FROM video_sources WHERE tenant_id=%s", (other_id,)).rowcount == 0
            assert conn.execute("UPDATE video_sources SET role='reference' WHERE tenant_id=%s", (other_id,)).rowcount == 0
            conn.rollback()
    with psycopg.connect("postgresql://cloudcut_owner@127.0.0.1:55432/cloudcut_test") as conn:
        for table in tables:
            flags = conn.execute("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname=%s", (table,)).fetchone()
            assert flags == (True, True), f"{table}: {flags}"
        ids = (seeded[0][0], seeded[1][0])
        assert conn.execute("SELECT count(*) FROM workspace_asset_versions WHERE tenant_id = ANY(%s::text[])", (list(ids),)).fetchone()[0] == 2
        assert conn.execute("SELECT count(*) FROM video_sources WHERE tenant_id = ANY(%s::text[])", (list(ids),)).fetchone()[0] == 2
        # Version-bound grants are non-null for every row, including existing-sample semantics.
        assert conn.execute("SELECT count(*) FROM authorization_grants WHERE asset_version_id IS NULL").fetchone()[0] == 0


def test_offset_pagination_pages_cover_all_projects_videos_assets_sources(client: TestClient, register, media_fixtures) -> None:
    owner = register(tenant_name="分页验收租户")
    headers = auth_header(owner)
    projects = [make_project(client, owner, f"分页项目 {i:02d}") for i in range(23)]
    project = projects[0]
    videos = [make_video(client, owner, project["id"], f"分页视频 {i:02d}") for i in range(23)]
    assets = [make_asset(client, owner, project["id"], media_fixtures["image"], f"分页素材 {i:02d}") for i in range(23)]
    raw_assets = [a["id"] for a in assets[:21]]
    for asset_id in raw_assets:
        add_source(client, owner, videos[0]["id"], {"asset_id": asset_id, "role": "visual"})

    def pages(path: str, expected_total: int, limit: int = 20) -> list[dict]:
        first = client.get(f"{BASE}{path}", headers=headers, params={"limit": limit, "offset": 0}).json()
        second = client.get(f"{BASE}{path}", headers=headers, params={"limit": limit, "offset": limit}).json()
        assert first["total"] == expected_total and second["total"] == expected_total
        assert len(first["items"]) == limit and len(second["items"]) == expected_total - limit
        assert first["limit"] == limit and first["offset"] == 0 and second["offset"] == limit
        combined = first["items"] + second["items"]
        assert len({row["id"] for row in combined}) == expected_total
        return combined

    listed_projects = pages("/projects?status=all", 23)
    assert {row["id"] for row in listed_projects} == {p["id"] for p in projects}
    listed_videos = pages(f"/projects/{project['id']}/videos?status=all", 23)
    assert {row["id"] for row in listed_videos} == {v["id"] for v in videos}
    listed_assets = pages(f"/assets?project_id={project['id']}&status=all", 23)
    assert {row["id"] for row in listed_assets} == {a["id"] for a in assets}
    listed_sources = pages(f"/videos/{videos[0]['id']}/sources", 21)
    assert {row["asset_id"] for row in listed_sources} == set(raw_assets)
    assert [row["sort_order"] for row in listed_sources] == list(range(21))

    # Offset beyond the end is an empty final page with the original total.
    end = client.get(f"{BASE}/projects?status=all&limit=20&offset=23", headers=headers).json()
    assert end["total"] == 23 and end["items"] == []
