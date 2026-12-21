from __future__ import annotations

import json
import hashlib
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.contexts.workflow_orchestration.adapters.worker import WorkflowWorker
from app.contexts.workflow_orchestration.adapters.media_renderer import render_timeline
from app.contexts.workflow_orchestration.domain.workflow import default_definition, validate_definition
from conftest import OBJECT_ROOT, ROOT, add_member, auth_header

BASE = "/api/v1"
WF = "/api/v1/workflow"
OWNER_DSN = "postgresql://cloudcut_owner@127.0.0.1:55432/cloudcut_test"
FFPROBE = str(ROOT / ".tools" / "runtime" / "bin" / "ffprobe")


def create_fixture_run(client: TestClient, session: dict, media_fixtures, *, grant: bool = True, title: str = "M2 自动验收", image_path: Path | None = None) -> dict:
    project = client.post(f"{BASE}/workspace/projects", headers=auth_header(session), json={"name": f"项目-{title}"}).json()
    video = client.post(f"{BASE}/workspace/projects/{project['id']}/videos", headers=auth_header(session),
                        json={"title": title, "target_duration_seconds": 2, "aspect_ratio": "9:16"}).json()
    selected_image = image_path or media_fixtures["image"]
    uploaded = client.post(f"{BASE}/workspace/projects/{project['id']}/assets", headers=auth_header(session),
                           files={"file": (selected_image.name, selected_image.read_bytes(), "image/png")}, data={"name": "画面"}).json()["asset"]
    source = client.post(f"{BASE}/workspace/videos/{video['id']}/sources", headers=auth_header(session),
                         json={"asset_id": uploaded["id"], "role": "visual"}).json()
    if grant:
        g = client.post(f"{BASE}/workspace/assets/{uploaded['id']}/authorizations", headers=auth_header(session), json={
            "subject_type": "asset", "subject_name": "M2 授权测试", "scopes": ["internal_review", "commercial_use", "edit", "publish"],
            "valid_from": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
            "valid_until": (datetime.now(timezone.utc) + timedelta(days=10)).isoformat(),
            "evidence_ref": "vault://m2/test/rights", "notes": "自动验收", "asset_version_id": uploaded["current_version_id"],
        })
        assert g.status_code == 201, g.text
    run = client.post(f"{WF}/projects/{project['id']}/videos/{video['id']}/runs", headers=auth_header(session), json={
        "title": title, "input_json": {"idea": "自动验收的咖啡短片", "timeline": {
            "aspect_ratio": "9:16", "width": 144, "height": 256, "fps": 24, "duration_seconds": 1.5,
            "items": {source["id"]: {"duration": 1.5, "title": "M2 真实渲染"}},
        }},
    })
    assert run.status_code == 201, run.text
    return {"project": project, "video": video, "asset": uploaded, "source": source, "run": run.json(), "tenant_id": session["active_tenant_id"]}


def get_run(client: TestClient, session: dict, run_id: str) -> dict:
    response = client.get(f"{WF}/runs/{run_id}", headers=auth_header(session))
    assert response.status_code == 200, response.text
    return response.json()


def drive_to_end(client: TestClient, session: dict, run_id: str, tenant_id: str, approve: bool = True) -> dict:
    worker = WorkflowWorker(f"pytest-{run_id[:8]}")
    for _ in range(15):
        run = get_run(client, session, run_id)
        if run["status"] in {"succeeded", "failed", "blocked", "cancelled"}:
            return run
        waiting = [task for task in run["tasks"] if task["status"] == "waiting_review"]
        if waiting:
            if not approve:
                return run
            task = waiting[0]
            artifact_id = next((a["id"] for a in reversed(run["artifacts"]) if a["task_id"] == task["id"]), None)
            decision = client.post(f"{WF}/reviews/{task['id']}/decision", headers=auth_header(session),
                                   json={"decision": "approved", "artifact_id": artifact_id})
            assert decision.status_code == 200, decision.text
        worker.drain(tenant_id, 30)
    raise AssertionError("workflow did not terminate in bounded rounds")


def test_definition_validation_gates_and_graph_limits() -> None:
    definition = default_definition()
    validated = validate_definition(definition, require_published=True)
    assert validated == {"nodes": 19, "edges": 18, "stage_codes": [f"N{i:02d}" for i in range(1, 20)]}
    assert {n["id"] for n in definition["nodes"] if n["gate"]} == {"N05", "N10", "N13", "N15"}
    missing = {"schema_version": 1, "nodes": definition["nodes"][:-1], "edges": []}
    with pytest.raises(ValueError, match="published_definition_requires_all_n01_n19"):
        validate_definition(missing, require_published=True)
    loop = {**definition, "edges": definition["edges"] + [{"source": "N19", "target": "N01", "condition": "always"}]}
    with pytest.raises(ValueError, match="cycle_detected"):
        validate_definition(loop)
    duplicate = {**definition, "nodes": definition["nodes"] + [dict(definition["nodes"][0])]}
    with pytest.raises(ValueError, match="duplicate_node_id"):
        validate_definition(duplicate)


def test_definition_api_versioning_rbac_draft_publish_and_gate_config(client: TestClient, register) -> None:
    owner = register(tenant_name="M2 定义租户")
    creator = add_member(client, owner, "creator")
    reviewer = add_member(client, owner, "reviewer")
    definition = default_definition("自定义编排")
    definition["nodes"][4]["gate"] = False  # configurable N05 gate
    forbidden = client.post(f"{WF}/definitions", headers=auth_header(creator), json={"name": "x", "definition": definition})
    assert forbidden.status_code == 403
    assert client.post(f"{WF}/definitions", headers=auth_header(reviewer), json={"name": "x", "definition": definition}).status_code == 403
    draft = client.post(f"{WF}/definitions", headers=auth_header(owner), json={"name": "自定义编排", "definition": definition})
    assert draft.status_code == 201, draft.text
    assert draft.json()["status"] == "draft" and draft.json()["version"] == 1
    edited_definition = {**definition, "nodes": [dict(n) for n in definition["nodes"]]}
    edited_definition["nodes"][9]["max_attempts"] = 5
    denied_edit = client.patch(f"{WF}/definitions/{draft.json()['id']}", headers=auth_header(creator), json={"definition": edited_definition})
    assert denied_edit.status_code == 403
    edited = client.patch(f"{WF}/definitions/{draft.json()['id']}", headers=auth_header(owner), json={"definition": edited_definition})
    assert edited.status_code == 200, edited.text
    assert edited.json()["name"] == "自定义编排" and edited.json()["checksum"] != draft.json()["checksum"]
    assert edited.json()["definition"]["nodes"][9]["max_attempts"] == 5
    definition = edited_definition
    assert client.patch(f"{WF}/definitions/{draft.json()['id']}", headers=auth_header(owner), json={"definition": {"nodes": [], "edges": []}}).status_code == 422
    published = client.post(f"{WF}/definitions/{draft.json()['id']}/publish", headers=auth_header(owner))
    assert published.status_code == 200 and published.json()["status"] == "published" and published.json()["checksum"]
    assert client.patch(f"{WF}/definitions/{draft.json()['id']}", headers=auth_header(owner), json={"definition": definition}).status_code == 409
    listing = client.get(f"{WF}/definitions", headers=auth_header(reviewer)).json()
    assert any(row["id"] == published.json()["id"] for row in listing)
    assert any(row["name"] == "default-n01-n19" and row["status"] == "published" for row in listing)
    # Changing the gate config requires a new definition version; the existing version remains published.
    second = {**definition, "nodes": [dict(n) for n in definition["nodes"]]}
    second["nodes"][4]["gate"] = True
    v2 = client.post(f"{WF}/definitions", headers=auth_header(owner), json={"name": "自定义编排", "definition": second, "publish": True})
    assert v2.status_code == 201 and v2.json()["version"] == 2 and v2.json()["status"] == "published"
    assert client.get(f"{WF}/definitions/{draft.json()['id']}", headers=auth_header(owner)).json()["definition"]["nodes"][4]["gate"] is False
    bad = {"nodes": [{"id": "N01", "stage_code": "N01", "kind": "stage"}], "edges": []}
    assert client.post(f"{WF}/definitions", headers=auth_header(owner), json={"name": "bad", "definition": bad, "publish": True}).status_code == 422


LEGACY_UNAPPROVED = pytest.mark.skip(reason="superseded quality gate: Apple frameworks and homemade heuristics are not admitted OSS substitutes; historical evidence only")


@LEGACY_UNAPPROVED
def test_real_n01_n19_worker_four_gates_ffmpeg_artifacts_zero_budget_and_rights(client: TestClient, register, media_fixtures, tmp_path: Path) -> None:
    owner = register(tenant_name="M2 真渲染租户")
    f = create_fixture_run(client, owner, media_fixtures)
    run_id, tid = f["run"]["id"], f["tenant_id"]
    first = drive_to_end(client, owner, run_id, tid, approve=False)
    assert first["status"] == "waiting_review" and [t["stage_code"] for t in first["tasks"] if t["status"] == "succeeded"] == ["N01", "N02", "N03", "N04"]
    assert next(t for t in first["tasks"] if t["stage_code"] == "N05")["status"] == "waiting_review"
    pending = client.get(f"{WF}/reviews/pending", headers=auth_header(owner)).json()
    assert any(t["run_id"] == run_id for t in pending)
    final = drive_to_end(client, owner, run_id, tid, approve=True)
    assert final["status"] == "succeeded", final.get("error_message")
    assert final["current_revision"] == 1 and len(final["tasks"]) == 19
    assert [t["stage_code"] for t in final["tasks"]] == [f"N{i:02d}" for i in range(1, 20)]
    assert all(t["status"] == "succeeded" for t in final["tasks"])
    free_n03 = next(t for t in final["tasks"] if t["stage_code"] == "N03")["output_json"]
    free_n04 = next(t for t in final["tasks"] if t["stage_code"] == "N04")["output_json"]
    free_n06 = next(t for t in final["tasks"] if t["stage_code"] == "N06")["output_json"]
    free_n19 = next(t for t in final["tasks"] if t["stage_code"] == "N19")["output_json"]
    assert free_n03["engine"] == "local_script_aligner" and free_n03["asr_performed"] is False
    assert free_n03["substitutes"] == "third_party_asr" and free_n03["free_local_alternative"] is True
    assert free_n03["model_status"] == "not_used_free_alternative"
    assert free_n04["engine"] == "local_template_copywriter" and free_n04["generated_by_neural_model"] is False
    assert free_n04["model_status"] == "not_used_free_alternative" and free_n04["script"]["cta"]
    assert free_n19["engine"] == "local_heuristic_strategy" and free_n19["model_status"] == "not_used_free_alternative"
    assert len(free_n19["recommendations"]) >= 2
    assert "not_integrated" not in json.dumps([free_n03, free_n04, free_n06, free_n19])
    smart = next(t for t in final["tasks"] if t["stage_code"] == "N11")
    assert smart["output_json"]["engine"] == "apple_vision_local"
    assert smart["output_json"]["vision"]["engine"] == "apple_vision_local"
    assert smart["output_json"]["vision"]["network_calls"] == 0
    assert smart["output_json"]["vision"]["image_width"] == 64 and smart["output_json"]["vision"]["image_height"] == 48
    assert smart["output_json"]["suggested_crop"]["width"] > 0
    assert smart["output_json"]["matte_status"] == "foreground_instance_mask_unavailable"
    assert len(final["reviews"]) == 4 and all(r["decision"] == "approved" for r in final["reviews"])
    assert [a["kind"] for a in final["artifacts"]] == ["audio_tts", "video_rough", "video_final"]
    assert len({r["artifact_id"] for r in final["reviews"] if r["artifact_id"]}) == 2
    with psycopg.connect(OWNER_DSN) as conn:
        zero = conn.execute("SELECT status, amount_fen, count(*) FROM workflow_zero_cost_holds WHERE run_id=%s GROUP BY status, amount_fen", (run_id,)).fetchall()
        assert zero == [("settled", 0, 19)]
        attempts = conn.execute("SELECT count(*), min(attempt_no), max(attempt_no) FROM stage_attempts a JOIN stage_tasks t ON t.id=a.task_id WHERE t.run_id=%s", (run_id,)).fetchone()
        assert attempts == (19, 1, 1)
        budget = conn.execute("SELECT limit_fen, spent_fen, reserved_fen, uncertain_fen, status FROM video_budgets WHERE video_id=%s", (f["video"]["id"],)).fetchone()
        assert budget == (1000, 0, 0, 0, "active")
        tts = final["artifacts"][0]
        assert tts["metadata_json"]["engine"] == "apple_avspeech_local"
        assert tts["metadata_json"]["voice"] == "Tingting" and tts["metadata_json"]["network_calls"] == 0
        assert tts["metadata_json"]["language"] == "zh-CN" and tts["size_bytes"] > 1000
        assert (OBJECT_ROOT / tts["object_key"]).is_file()
        for artifact in [a for a in final["artifacts"] if a["kind"] in {"video_rough", "video_final"}]:
            assert artifact["metadata_json"]["audio_roles"] == ["voiceover"]
            assert artifact["metadata_json"]["audio_tracks"] == 1
            assert any(row["role"] == "voiceover" and row["generated"] is True for row in artifact["metadata_json"]["rendered_from_assets"])
            assert len(artifact["metadata_json"]["captions"]) >= 1
            assert artifact["metadata_json"]["subtitle_policy"] == "script_driven_proportional_no_asr"
            path = OBJECT_ROOT / artifact["object_key"]
            assert path.is_file() and path.stat().st_size == artifact["size_bytes"]
            completed = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration,size:stream=codec_name,width,height,r_frame_rate", "-of", "json", str(path)], capture_output=True, text=True, check=True)
            probe = json.loads(completed.stdout)
            assert probe["format"]["duration"] == "1.500000"
            assert {s["codec_name"] for s in probe["streams"]} == {"h264", "aac"}
            video_stream = next(s for s in probe["streams"] if s["codec_name"] == "h264")
            expected = (144, 256) if artifact["kind"] == "video_final" else None
            if expected:
                assert (video_stream["width"], video_stream["height"]) == expected
            assert video_stream["r_frame_rate"] == "24/1"
    downloaded = client.get(f"{WF}/artifacts/{final['artifacts'][-1]['id']}/content", headers=auth_header(owner))
    assert downloaded.status_code == 200 and len(downloaded.content) == final["artifacts"][-1]["size_bytes"]
    exported = client.post(f"{WF}/artifacts/{final['artifacts'][-1]['id']}/exports", headers=auth_header(owner), json={"formats": ["gif", "webp", "wav", "mp3"]})
    assert exported.status_code == 201, exported.text
    exports = exported.json()["exports"]
    assert [row["kind"] for row in exports] == ["export_gif", "export_webp", "export_wav", "export_mp3"]
    magic = {"export_gif": b"GIF89a", "export_webp": b"RIFF", "export_wav": b"RIFF", "export_mp3": b"ID3"}
    for row in exports:
        content = client.get(f"{WF}/artifacts/{row['id']}/content", headers=auth_header(owner))
        assert content.status_code == 200 and len(content.content) == row["size_bytes"] > 500
        assert content.content.startswith(magic[row["kind"]]), (row["kind"], content.content[:8])
        assert hashlib.sha256(content.content).hexdigest() == row["sha256"]
        assert row["metadata_json"]["source_artifact_id"] == final["artifacts"][-1]["id"]
        assert row["metadata_json"]["source_sha256"] == final["artifacts"][-1]["sha256"]
    invalid = client.post(f"{WF}/artifacts/{final['artifacts'][-1]['id']}/exports", headers=auth_header(owner), json={"formats": ["avi"]})
    assert invalid.status_code == 422
    non_final = client.post(f"{WF}/artifacts/{final['artifacts'][0]['id']}/exports", headers=auth_header(owner), json={"formats": ["wav"]})
    assert non_final.status_code == 404
    variants = client.post(f"{WF}/artifacts/{final['artifacts'][-1]['id']}/variants", headers=auth_header(owner), json={"variants": [
        {"label": "square_social", "width": 120, "height": 120, "fps": 30},
        {"label": "landscape_preview", "width": 160, "height": 90, "fps": 25},
    ]})
    assert variants.status_code == 201, variants.text
    rows = variants.json()["variants"]
    assert [r["kind"] for r in rows] == ["variant_square_social", "variant_landscape_preview"]
    for row, expected in zip(rows, [(120, 120, "30/1"), (160, 90, "25/1")]):
        assert row["metadata_json"]["source_artifact_id"] == final["artifacts"][-1]["id"]
        assert row["metadata_json"]["source_sha256"] == final["artifacts"][-1]["sha256"]
        payload = client.get(f"{WF}/artifacts/{row['id']}/content", headers=auth_header(owner))
        assert payload.status_code == 200 and hashlib.sha256(payload.content).hexdigest() == row["sha256"]
        path = tmp_path / row["name"]
        path.write_bytes(payload.content)
        probe = json.loads(subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration:stream=codec_name,width,height,r_frame_rate", "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout)
        assert abs(float(probe["format"]["duration"]) - 1.5) <= 0.06
        assert {s["codec_name"] for s in probe["streams"]} == {"h264", "aac"}
        vs = next(s for s in probe["streams"] if s["codec_name"] == "h264")
        assert (vs["width"], vs["height"], vs["r_frame_rate"]) == (expected[0], expected[1], expected[2])
    bad_variant = client.post(f"{WF}/artifacts/{final['artifacts'][-1]['id']}/variants", headers=auth_header(owner), json={"variants": [{"label": "odd", "width": 121, "height": 120, "fps": 30}]})
    assert bad_variant.status_code == 422


@LEGACY_UNAPPROVED
def test_rights_gate_blocks_rough_render_with_exact_version_and_all_four_scopes(client: TestClient, register, media_fixtures) -> None:
    owner = register(tenant_name="M2 授权门禁租户")
    f = create_fixture_run(client, owner, media_fixtures, grant=False, title="无授权阻断")
    blocked = drive_to_end(client, owner, f["run"]["id"], f["tenant_id"], approve=True)
    # drive stops at each waiting review; after N05 is approved the worker retries the render until max attempts and blocks.
    blocked = drive_to_end(client, owner, f["run"]["id"], f["tenant_id"], approve=True)
    assert blocked["status"] == "blocked"
    n09 = next(t for t in blocked["tasks"] if t["stage_code"] == "N09")
    assert n09["status"] == "blocked" and n09["error_code"] == "stage_blocked" and "rights_missing" in n09["error_message"]
    assert f["asset"]["id"] in n09["error_message"] and f["asset"]["current_version_id"] in n09["error_message"]
    assert "publish" in n09["error_message"] and "commercial_use" in n09["error_message"]
    assert not any(a["kind"] in {"video_rough", "video_final"} for a in blocked["artifacts"])
    # Only three scopes is still insufficient.
    grant = client.post(f"{BASE}/workspace/assets/{f['asset']['id']}/authorizations", headers=auth_header(owner), json={
        "subject_type": "asset", "subject_name": "缺一项", "scopes": ["internal_review", "commercial_use", "edit"],
        "valid_from": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(), "evidence_ref": "vault://m2/incomplete",
        "asset_version_id": f["asset"]["current_version_id"],
    })
    assert grant.status_code == 201
    other = create_fixture_run(client, owner, media_fixtures, grant=False, title="只有三scope阻断")
    client.post(f"{BASE}/workspace/assets/{other['asset']['id']}/authorizations", headers=auth_header(owner), json={
        "subject_type": "asset", "subject_name": "缺publish", "scopes": ["internal_review", "commercial_use", "edit"],
        "valid_from": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(), "evidence_ref": "vault://m2/three",
        "asset_version_id": other["asset"]["current_version_id"],
    })
    assert drive_to_end(client, owner, other["run"]["id"], other["tenant_id"], approve=True)["status"] == "blocked"


@LEGACY_UNAPPROVED
def test_reject_creates_new_immutable_revision_invalidates_old_approval_and_reuses_budget(client: TestClient, register, media_fixtures) -> None:
    owner = register(tenant_name="M2 退回租户")
    f = create_fixture_run(client, owner, media_fixtures, title="退回重做")
    run_id, tid = f["run"]["id"], f["tenant_id"]
    worker = WorkflowWorker("pytest-reject")
    worker.drain(tid, 20)
    first = get_run(client, owner, run_id)
    n05 = next(t for t in first["tasks"] if t["status"] == "waiting_review")
    rejected = client.post(f"{WF}/reviews/{n05['id']}/decision", headers=auth_header(owner), json={"decision": "rejected", "reason": "脚本方向调整"})
    assert rejected.status_code == 200 and rejected.json()["decision"] == "rejected"
    second = get_run(client, owner, run_id)
    assert second["current_revision"] == 2 and second["status"] == "queued"
    assert second["revision"]["revision_number"] == 2 and second["revision"]["parent_revision_id"] == first["revision"]["id"]
    assert second["revision"]["trigger_reason"] == "脚本方向调整" and second["revision"]["input_json"]["previous_review_rejection"]["reason"] == "脚本方向调整"
    assert len(second["tasks"]) == 19 and second["tasks"][0]["input_revision"] == 2
    assert all(t["id"] not in {old["id"] for old in first["tasks"]} for t in second["tasks"])
    assert len(second["reviews"]) == 1 and second["reviews"][0]["decision"] == "rejected"
    with psycopg.connect(OWNER_DSN) as conn:
        history = conn.execute("SELECT count(*) FROM stage_tasks WHERE run_id=%s", (run_id,)).fetchone()[0]
        revisions = conn.execute("SELECT count(*) FROM workflow_revisions WHERE run_id=%s", (run_id,)).fetchone()[0]
        assert history == 38 and revisions == 2
        with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="immutable"):
            conn.execute("UPDATE review_decisions SET reason='tampered' WHERE run_id=%s", (run_id,))
        conn.rollback()
        with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="immutable"):
            conn.execute("UPDATE workflow_revisions SET input_json='{}' WHERE run_id=%s", (run_id,))
        conn.rollback()
        budgets = conn.execute("SELECT count(*) FROM video_budgets WHERE video_id=%s", (f["video"]["id"],)).fetchone()[0]
        assert budgets == 1
    final = drive_to_end(client, owner, run_id, tid, approve=True)
    assert final["status"] == "succeeded" and final["current_revision"] == 2
    assert len([r for r in final["reviews"] if r["decision"] == "approved"]) == 4
    with psycopg.connect(OWNER_DSN) as conn:
        assert conn.execute("SELECT count(*) FROM video_budgets WHERE video_id=%s", (f["video"]["id"],)).fetchone()[0] == 1
        assert conn.execute("SELECT count(*) FROM video_budgets WHERE video_id=%s AND limit_fen=1000 AND spent_fen=0", (f["video"]["id"],)).fetchone()[0] == 1


def test_lease_expiry_fencing_cancel_rbac_and_tenant_isolation(client: TestClient, register, media_fixtures) -> None:
    owner = register(tenant_name="M2 租约租户")
    creator = add_member(client, owner, "creator")
    reviewer = add_member(client, owner, "reviewer")
    operator = add_member(client, owner, "operator")
    outsider = register(tenant_name="M2 外部租户")
    f = create_fixture_run(client, owner, media_fixtures, title="租约 fencing")
    run_id, tid = f["run"]["id"], f["tenant_id"]
    assert client.get(f"{WF}/runs/{run_id}", headers=auth_header(outsider)).status_code == 404
    assert client.post(f"{WF}/projects/{f['project']['id']}/videos/{f['video']['id']}/runs", headers=auth_header(outsider), json={"title": "hijack"}).status_code == 404
    for member in (reviewer, operator):
        assert client.get(f"{WF}/runs/{run_id}", headers=auth_header(member)).status_code == 200
        denied = client.post(f"{WF}/runs/{run_id}/cancel", headers=auth_header(member))
        assert denied.status_code == 403
        decision = client.post(f"{WF}/reviews/{get_run(client, owner, run_id)['tasks'][0]['id']}/decision", headers=auth_header(member), json={"decision": "approved"})
        assert decision.status_code == (403 if member is operator else 409)

    old = WorkflowWorker("worker-old")
    data1 = old.claim_next(tid, lease_seconds=-1)
    assert data1 is not None and data1["lease_token"] == 1 and data1["stage_code"] == "N01"
    new = WorkflowWorker("worker-new")
    data2 = new.claim_next(tid, lease_seconds=60)
    assert data2 is not None and data2["task_id"] == data1["task_id"] and data2["lease_token"] == 2 and data2["attempt_no"] == 2
    data1["tenant_id"] = tid
    assert old.process(data1) is False  # stale fencing token cannot write after lease takeover
    data2["tenant_id"] = tid
    assert new.process(data2) is True
    with psycopg.connect(OWNER_DSN) as conn:
        states = conn.execute("SELECT attempt_no, status, worker_id FROM stage_attempts WHERE task_id=%s ORDER BY attempt_no", (data1["task_id"],)).fetchall()
        assert states == [(1, "lease_expired", "worker-old"), (2, "succeeded", "worker-new")]
    # Owner can cancel; queued/pending tasks cancel and worker claims nothing further.
    cancelled = client.post(f"{WF}/runs/{run_id}/cancel", headers=auth_header(owner))
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
    worker = WorkflowWorker("pytest-cancel")
    assert worker.claim_next(tid) is None or worker.claim_next(tid)["run_id"] != run_id


@LEGACY_UNAPPROVED
def test_deterministic_publish_plan_package_confirm_receipt_and_conflicts(client: TestClient, register, media_fixtures) -> None:
    owner = register(tenant_name="M2 发布租户")
    creator = add_member(client, owner, "creator")
    reviewer = add_member(client, owner, "reviewer")
    outsider = register(tenant_name="M2 发布外部租户")
    f = create_fixture_run(client, owner, media_fixtures, title="发布 Dry-run")
    run_id, tid = f["run"]["id"], f["tenant_id"]
    early = client.post(f"{WF}/publish/plans", headers=auth_header(owner), json={"run_id": run_id, "title": "尚未批准", "platform": "dry_run"})
    assert early.status_code == 409 and early.json()["error"]["code"] == "publish_run_not_approved"
    final = drive_to_end(client, owner, run_id, tid, approve=True)
    assert final["status"] == "succeeded"
    for member, expected in ((creator, 404), (reviewer, 403)):
        denied = client.post(f"{WF}/publish/plans", headers=auth_header(member), json={"run_id": run_id, "title": "越权", "platform": "dry_run"})
        assert denied.status_code == expected
    scheduled = "2026-12-22T10:00:00+08:00"
    created = client.post(f"{WF}/publish/plans", headers=auth_header(owner), json={
        "run_id": run_id, "title": "M2 自动发布", "description": "只模拟", "platform": "douyin_dry_run", "scheduled_at": scheduled,
    })
    assert created.status_code == 201, created.text
    plan = created.json()
    assert plan["status"] == "scheduled" and plan["version"] == 1 and plan["platform"] == "douyin_dry_run"
    updated = client.patch(f"{WF}/publish/plans/{plan['id']}", headers=auth_header(owner), json={"title": "M2 自动发布改", "description": "更新说明", "scheduled_at": "2026-12-23T09:30:00+08:00"})
    assert updated.status_code == 200 and updated.json()["version"] == 2 and updated.json()["title"] == "M2 自动发布改"
    package = client.post(f"{WF}/publish/plans/{plan['id']}/package", headers=auth_header(owner))
    assert package.status_code == 200, package.text
    p = package.json()
    assert len(p["package_sha256"]) == 64 and p["manifest_json"]["artifact_sha256"] == final["artifacts"][-1]["sha256"]
    assert p["manifest_json"]["dry_run"] is True and p["manifest_json"]["external_network"] is False
    # Package creation locks mutable fields; repeated package creation conflicts.
    assert client.patch(f"{WF}/publish/plans/{plan['id']}", headers=auth_header(owner), json={"title": "x"}).status_code == 409
    assert client.post(f"{WF}/publish/plans/{plan['id']}/package", headers=auth_header(owner)).status_code == 409
    forbidden_confirm = client.post(f"{WF}/publish/plans/{plan['id']}/confirm", headers=auth_header(reviewer), json={"simulate": "succeeded"})
    assert forbidden_confirm.status_code == 403
    confirmed = client.post(f"{WF}/publish/plans/{plan['id']}/confirm", headers=auth_header(owner), json={"simulate": "unknown"})
    assert confirmed.status_code == 200, confirmed.text
    receipt = confirmed.json()
    assert receipt["outcome"] == "unknown" and receipt["plan_status"] == "unknown"
    assert receipt["receipt_json"]["mode"] == "deterministic_dry_run" and receipt["receipt_json"]["simulated"] is True
    assert receipt["receipt_json"]["external_network"] is False and receipt["receipt_json"]["public_publish"] is False
    assert receipt["receipt_json"]["browser_launched"] is False and receipt["receipt_json"]["package_sha256"] == p["package_sha256"]
    assert client.post(f"{WF}/publish/plans/{plan['id']}/confirm", headers=auth_header(owner), json={"simulate": "succeeded"}).status_code == 409
    detail = client.get(f"{WF}/publish/plans/{plan['id']}", headers=auth_header(owner)).json()
    assert detail["status"] == "unknown" and len(detail["receipts"]) == 1 and detail["package"]["package_sha256"] == p["package_sha256"]
    listing = client.get(f"{WF}/publish/plans", headers=auth_header(owner)).json()
    assert listing["total"] == 1 and listing["items"][0]["id"] == plan["id"]
    assert client.get(f"{WF}/publish/plans/{plan['id']}", headers=auth_header(reviewer)).status_code == 200
    assert client.get(f"{WF}/publish/plans/{plan['id']}", headers=auth_header(outsider)).status_code == 404
    with psycopg.connect(OWNER_DSN) as conn:
        with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="immutable"):
            conn.execute("UPDATE publish_packages SET title='tamper' WHERE id=%s", (p["id"],))
        conn.rollback()
        with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="immutable"):
            conn.execute("DELETE FROM publish_receipts WHERE id=%s", (receipt["id"],))
        conn.rollback()


@LEGACY_UNAPPROVED
def test_m2_postgres_rls_and_append_only_guards(client: TestClient, register, media_fixtures) -> None:
    seeded = []
    for label in ("M2 RLS 甲", "M2 RLS 乙"):
        session = register(tenant_name=label)
        f = create_fixture_run(client, session, media_fixtures, title=f"{label}运行")
        WorkflowWorker(f"rls-{label}").drain(f["tenant_id"], 5)
        seeded.append((f["tenant_id"], f["run"]["id"]))
    tables = ("workflow_definitions", "workflow_runs", "workflow_revisions", "stage_tasks", "stage_attempts", "workflow_artifacts", "review_decisions", "publish_plans", "publish_packages", "publish_receipts", "workflow_zero_cost_holds")
    app_dsn = "postgresql://cloudcut_app:cloudcut_local_dev@127.0.0.1:55432/cloudcut_test"
    with psycopg.connect(app_dsn) as conn:
        for table in tables:
            assert conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
    for own, other in ((seeded[0][0], seeded[1][0]), (seeded[1][0], seeded[0][0])):
        with psycopg.connect(app_dsn) as conn:
            conn.execute("SELECT set_config('app.tenant_id', %s, true)", (own,))
            runs = conn.execute("SELECT tenant_id::text FROM workflow_runs").fetchall()
            assert runs and {r[0] for r in runs} == {own}
            assert conn.execute("SELECT count(*) FROM workflow_runs WHERE tenant_id=%s", (other,)).fetchone()[0] == 0
            assert conn.execute("UPDATE workflow_runs SET title='tamper' WHERE tenant_id=%s", (other,)).rowcount == 0
            conn.rollback()
    with psycopg.connect(OWNER_DSN) as conn:
        for table in tables:
            flags = conn.execute("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname=%s", (table,)).fetchone()
            assert flags == (True, True), f"{table}: {flags}"
        for statement in (
            "UPDATE workflow_revisions SET trigger_reason='tamper'",
            "DELETE FROM review_decisions",
            "UPDATE workflow_artifacts SET name='tamper'",
        ):
            with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="immutable"):
                conn.execute(statement)
            conn.rollback()


@LEGACY_UNAPPROVED
def test_visual_definition_with_python_and_loopback_http_nodes_really_executes(client: TestClient, register, media_fixtures) -> None:
    owner = register(tenant_name="M2 扩展节点租户")
    f = create_fixture_run(client, owner, media_fixtures, title="扩展节点基础")
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length))
            calls.append(payload)
            body = json.dumps({"echo_node": payload["node_id"], "iteration": payload["iteration"]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        definition = default_definition("扩展节点图")
        definition["edges"] = [e for e in definition["edges"] if not (e["source"] == "N08" and e["target"] == "N09")]
        definition["edges"] += [
            {"source": "N08", "target": "py-enrich", "condition": "always"},
            {"source": "py-enrich", "target": "http-echo", "condition": "always"},
            {"source": "http-echo", "target": "N09", "condition": "always"},
        ]
        python_code = (
            "import json,sys\n"
            "data=json.load(sys.stdin)\n"
            "print(json.dumps({'node':data['node_id'],'iteration':data['iteration'],'idea':data['input'].get('idea')}))\n"
        )
        definition["nodes"] += [
            {"id": "py-enrich", "kind": "python", "stage_name": "Python扩展", "code": python_code,
             "loop": {"count": 1}, "max_attempts": 2, "timeout_seconds": 5, "position": {"x": 100, "y": 900}},
            {"id": "http-echo", "kind": "http", "stage_name": "HTTP回环", "url": f"http://127.0.0.1:{server.server_port}/echo",
             "method": "POST", "headers": {}, "loop": {"count": 3}, "max_attempts": 2, "timeout_seconds": 5, "position": {"x": 400, "y": 900}},
        ]
        assert client.post(f"{WF}/definitions", headers=auth_header(owner), json={"name": "非回环节点", "definition": {**definition, "nodes": definition["nodes"] + [{"id": "web", "kind": "http", "url": "http://example.com/hook"}]}}).status_code == 422
        created = client.post(f"{WF}/definitions", headers=auth_header(owner), json={"name": "扩展节点图", "definition": definition, "publish": True})
        assert created.status_code == 201, created.text
        run = client.post(f"{WF}/projects/{f['project']['id']}/videos/{f['video']['id']}/runs", headers=auth_header(owner), json={
            "title": "扩展图真实执行", "definition_id": created.json()["id"],
            "input_json": {"idea": "扩展节点烟测", "timeline": {"aspect_ratio": "9:16", "width": 144, "height": 256, "fps": 24, "duration_seconds": 1, "items": {}}},
        })
        assert run.status_code == 201, run.text
        final = drive_to_end(client, owner, run.json()["id"], f["tenant_id"], approve=True)
        assert final["status"] == "succeeded", final.get("error_message")
        assert len(final["tasks"]) == 21 and final["definition_version"] == 1
        py_task = next(t for t in final["tasks"] if t["node_key"] == "py-enrich")
        http_task = next(t for t in final["tasks"] if t["node_key"] == "http-echo")
        assert py_task["output_json"]["engine"] == "python_isolated_subprocess"
        assert py_task["output_json"]["iterations"] == 1
        assert http_task["output_json"]["engine"] == "loopback_http"
        assert http_task["output_json"]["iterations"] == 3
        assert len(calls) == 3 and [c["iteration"] for c in calls] == [1, 2, 3]
        assert all(c["run_id"] == run.json()["id"] for c in calls)
        assert [a["kind"] for a in final["artifacts"]] == ["audio_tts", "video_rough", "video_final"]
    finally:
        server.shutdown()
        server.server_close()


@LEGACY_UNAPPROVED
def test_conditional_output_edges_execute_selected_branch_and_skip_other(client: TestClient, register, media_fixtures) -> None:
    owner = register(tenant_name="M2 条件分支租户")
    f = create_fixture_run(client, owner, media_fixtures, title="条件分支基础")
    definition = default_definition("条件路由图")
    definition["edges"] = [e for e in definition["edges"] if not (e["source"] == "N04" and e["target"] == "N05")]
    definition["edges"] += [
        {"source": "N04", "target": "branch-match", "condition": "equals:engine:local_template_copywriter"},
        {"source": "N04", "target": "branch-skip", "condition": "equals:engine:never"},
        {"source": "branch-match", "target": "N05", "condition": "always"},
        {"source": "branch-skip", "target": "N05", "condition": "always"},
    ]
    definition["nodes"] += [
        {"id": "branch-match", "kind": "python", "stage_name": "匹配分支", "code": "import json,sys\nd=json.load(sys.stdin);print(json.dumps({'selected':True,'iteration':d['iteration']}))", "max_attempts": 2, "position": {"x": 100, "y": 850}},
        {"id": "branch-skip", "kind": "python", "stage_name": "未选分支", "code": "raise RuntimeError('must never execute')", "max_attempts": 2, "position": {"x": 350, "y": 850}},
    ]
    created = client.post(f"{WF}/definitions", headers=auth_header(owner), json={"name": "条件路由图", "definition": definition, "publish": True})
    assert created.status_code == 201, created.text
    run = client.post(f"{WF}/projects/{f['project']['id']}/videos/{f['video']['id']}/runs", headers=auth_header(owner), json={
        "title": "条件分支真实执行", "definition_id": created.json()["id"],
        "input_json": {"idea": "条件路由", "timeline": {"aspect_ratio": "9:16", "width": 144, "height": 256, "fps": 24, "duration_seconds": 1, "items": {}}},
    })
    assert run.status_code == 201
    final = drive_to_end(client, owner, run.json()["id"], f["tenant_id"], approve=True)
    assert final["status"] == "succeeded", final.get("error_message")
    match = next(t for t in final["tasks"] if t["node_key"] == "branch-match")
    skipped = next(t for t in final["tasks"] if t["node_key"] == "branch-skip")
    assert match["status"] == "succeeded" and match["output_json"]["result"]["selected"] is True
    assert skipped["status"] == "skipped" and skipped["attempt"] == 0 and skipped["output_json"]["skipped"] is True
    assert len(final["artifacts"]) == 3


@LEGACY_UNAPPROVED
def test_collection_map_node_executes_bounded_items_and_returns_mapped_results(client: TestClient, register, media_fixtures) -> None:
    owner = register(tenant_name="M2 Map租户")
    f = create_fixture_run(client, owner, media_fixtures, title="Map基础")
    definition = default_definition("集合Map图")
    definition["edges"] = [e for e in definition["edges"] if not (e["source"] == "N08" and e["target"] == "N09")]
    definition["edges"] += [
        {"source": "N08", "target": "map-double", "condition": "always"},
        {"source": "map-double", "target": "N09", "condition": "always"},
    ]
    definition["nodes"].append({
        "id": "map-double", "kind": "python", "stage_name": "Map倍乘", "max_attempts": 2,
        "map": {"items_key": "values", "concurrency": 1},
        "code": "import json,sys\nd=json.load(sys.stdin);print(json.dumps({'doubled':d['item']*2,'iteration':d['iteration']}))",
        "position": {"x": 100, "y": 900},
    })
    created = client.post(f"{WF}/definitions", headers=auth_header(owner), json={"name": "集合Map图", "definition": definition, "publish": True})
    assert created.status_code == 201, created.text
    run = client.post(f"{WF}/projects/{f['project']['id']}/videos/{f['video']['id']}/runs", headers=auth_header(owner), json={
        "title": "Map真实执行", "definition_id": created.json()["id"],
        "input_json": {"idea": "Map", "values": [3, 5, 7], "timeline": {"aspect_ratio": "9:16", "width": 144, "height": 256, "fps": 24, "duration_seconds": 1, "items": {}}},
    })
    assert run.status_code == 201
    final = drive_to_end(client, owner, run.json()["id"], f["tenant_id"], approve=True)
    assert final["status"] == "succeeded", final.get("error_message")
    mapped = next(t for t in final["tasks"] if t["node_key"] == "map-double")
    assert mapped["status"] == "succeeded" and mapped["output_json"]["iterations"] == 3
    assert mapped["output_json"]["result"] == [
        {"doubled": 6, "iteration": 1}, {"doubled": 10, "iteration": 2}, {"doubled": 14, "iteration": 3},
    ]
    # Too many Map items are rejected explicitly before executing any item.
    too_many = client.post(f"{WF}/projects/{f['project']['id']}/videos/{f['video']['id']}/runs", headers=auth_header(owner), json={
        "title": "Map超限", "definition_id": created.json()["id"], "input_json": {"values": list(range(101))},
    })
    assert too_many.status_code == 201
    worker = WorkflowWorker("pytest-map-limit")
    worker.drain(f["tenant_id"], 30)
    gated = get_run(client, owner, too_many.json()["id"])
    review_task = next(t for t in gated["tasks"] if t["status"] == "waiting_review")
    approved = client.post(f"{WF}/reviews/{review_task['id']}/decision", headers=auth_header(owner), json={"decision": "approved"})
    assert approved.status_code == 200
    worker.drain(f["tenant_id"], 30)
    limited = get_run(client, owner, too_many.json()["id"])
    map_task = next(t for t in limited["tasks"] if t["node_key"] == "map-double")
    assert map_task["status"] == "queued" and map_task["attempt"] == 1
    assert "map_node_requires_bounded_list" in map_task["error_message"]


def test_ffmpeg_multitrack_voice_music_ducking_fades_and_transform_filters(tmp_path: Path, media_fixtures) -> None:
    sources = [
        {"kind": "image", "path": media_fixtures["image"], "role": "visual", "duration": 1.5, "title": "M2 混音测试",
         "fade_in": 0.25, "fade_out": 0.25, "volume": 1.0,
         "filters": {"brightness": 0.05, "contrast": 1.1, "saturation": 1.2, "blur": 1.0, "sharpen": 0.5, "grayscale": False},
         "transform": {"scale": 1.05, "rotation": 2.0}},
        {"kind": "audio", "path": media_fixtures["audio"], "role": "voiceover", "duration": 1.5, "volume": 1.0, "fade_in": 0.1, "fade_out": 0.1, "loop": True},
        {"kind": "audio", "path": media_fixtures["audio"], "role": "music", "duration": 1.5, "volume": 0.35, "fade_in": 0.2, "fade_out": 0.2, "loop": True},
    ]
    timeline = {"width": 160, "height": 160, "fps": 24, "duration_seconds": 1.5, "aspect_ratio": "1:1"}
    output = tmp_path / "enhanced.mp4"
    metadata = render_timeline(sources, timeline, output)
    assert metadata["shots"] == 1 and metadata["audio_tracks"] == 2 and metadata["duration_seconds"] == 1.5
    assert metadata["width"] == 160 and metadata["height"] == 160 and metadata["fps"] == 24
    completed = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration:stream=codec_name,width,height,r_frame_rate", "-of", "json", str(output)], capture_output=True, text=True, check=True)
    probe = json.loads(completed.stdout)
    assert probe["format"]["duration"] == "1.500000"
    assert {s["codec_name"] for s in probe["streams"]} == {"h264", "aac"}
    video = next(s for s in probe["streams"] if s["codec_name"] == "h264")
    assert (video["width"], video["height"]) == (160, 160) and video["r_frame_rate"] == "24/1"


@LEGACY_UNAPPROVED
def test_on_failure_edge_recovers_run_without_erasing_failed_attempt(client: TestClient, register, media_fixtures) -> None:
    owner = register(tenant_name="M2 失败恢复租户")
    f = create_fixture_run(client, owner, media_fixtures, title="失败分支基础")
    definition = default_definition("失败恢复图")
    definition["edges"] = [e for e in definition["edges"] if not (e["source"] == "N08" and e["target"] == "N09")]
    definition["edges"] += [
        {"source": "N08", "target": "flaky", "condition": "always"},
        {"source": "flaky", "target": "fallback", "condition": "on_failure"},
        {"source": "flaky", "target": "N09", "condition": "always"},
        {"source": "fallback", "target": "N09", "condition": "always"},
    ]
    definition["nodes"] += [
        {"id": "flaky", "kind": "python", "stage_name": "可控失败节点", "code": "raise RuntimeError('planned_failure_for_fallback')", "max_attempts": 1, "position": {"x": 100, "y": 850}},
        {"id": "fallback", "kind": "python", "stage_name": "失败补偿", "code": "import json,sys\nd=json.load(sys.stdin);print(json.dumps({'recovered':True,'run_id':d['run_id']}))", "max_attempts": 2, "position": {"x": 350, "y": 850}},
    ]
    created = client.post(f"{WF}/definitions", headers=auth_header(owner), json={"name": "失败恢复图", "definition": definition, "publish": True})
    assert created.status_code == 201, created.text
    run = client.post(f"{WF}/projects/{f['project']['id']}/videos/{f['video']['id']}/runs", headers=auth_header(owner), json={
        "title": "失败恢复真实执行", "definition_id": created.json()["id"],
        "input_json": {"idea": "失败分支", "timeline": {"aspect_ratio": "9:16", "width": 144, "height": 256, "fps": 24, "duration_seconds": 1, "items": {}}},
    })
    assert run.status_code == 201
    final = drive_to_end(client, owner, run.json()["id"], f["tenant_id"], approve=True)
    assert final["status"] == "succeeded", final.get("error_message")
    failed = next(t for t in final["tasks"] if t["node_key"] == "flaky")
    fallback = next(t for t in final["tasks"] if t["node_key"] == "fallback")
    assert failed["status"] == "failed" and failed["attempt"] == 1 and "planned_failure_for_fallback" in failed["error_message"]
    assert fallback["status"] == "succeeded" and fallback["output_json"]["result"]["recovered"] is True
    assert len(final["artifacts"]) == 3
    with psycopg.connect(OWNER_DSN) as conn:
        states = conn.execute("SELECT attempt_no,status,error_message FROM stage_attempts WHERE task_id=%s", (failed["id"],)).fetchall()
        assert len(states) == 1 and states[0][0] == 1 and states[0][1] == "failed" and "planned_failure" in states[0][2]


@LEGACY_UNAPPROVED
def test_apple_vision_foreground_matte_becomes_immutable_workflow_artifact(client: TestClient, register, media_fixtures, tmp_path: Path) -> None:
    owner = register(tenant_name="M2 Vision Matting租户")
    subject = tmp_path / "subject.png"
    subprocess.run([
        str(ROOT / ".tools" / "runtime" / "bin" / "ffmpeg"), "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "color=c=0x203050:s=256x256",
        "-vf", "drawbox=x=98:y=58:w=60:h=120:color=0xffd0a0:t=fill,drawbox=x=86:y=36:w=84:h=40:color=0x603020:t=fill",
        "-frames:v", "1", str(subject),
    ], check=True)
    f = create_fixture_run(client, owner, media_fixtures, title="Vision Matting", image_path=subject)
    final = drive_to_end(client, owner, f["run"]["id"], f["tenant_id"], approve=True)
    assert final["status"] == "succeeded", final.get("error_message")
    assert [a["kind"] for a in final["artifacts"]] == ["audio_tts", "video_rough", "image_matte", "video_final"]
    matte = next(a for a in final["artifacts"] if a["kind"] == "image_matte")
    assert matte["mime_type"] == "image/png" and matte["size_bytes"] == 1831
    assert matte["metadata_json"]["engine"] == "apple_vision_foreground_mask"
    assert matte["metadata_json"]["instances"] == 1 and matte["metadata_json"]["network_calls"] == 0
    assert matte["metadata_json"]["source_asset_id"] == f["asset"]["id"]
    assert matte["metadata_json"]["source_version_id"] == f["asset"]["current_version_id"]
    content = client.get(f"{WF}/artifacts/{matte['id']}/content", headers=auth_header(owner))
    assert content.status_code == 200 and content.content.startswith(b"\x89PNG\r\n\x1a\n")
    assert hashlib.sha256(content.content).hexdigest() == matte["sha256"]
    n11 = next(t for t in final["tasks"] if t["stage_code"] == "N11")
    assert n11["output_json"]["matte_status"] == "created" and n11["output_json"]["matte_artifact_id"] == matte["id"]
    for kind in ("video_rough", "video_final"):
        rendered = next(a for a in final["artifacts"] if a["kind"] == kind)
        visual_lineage = next(row for row in rendered["metadata_json"]["rendered_from_assets"] if row["role"] == "visual")
        assert visual_lineage["matte_applied"] is (kind == "video_final")
        if kind == "video_final":
            assert visual_lineage["matte_artifact_id"] == matte["id"]
    def corner_rgb(kind: str) -> bytes:
        artifact = next(a for a in final["artifacts"] if a["kind"] == kind)
        return subprocess.run([
            str(ROOT / ".tools" / "runtime" / "bin" / "ffmpeg"), "-hide_banner", "-loglevel", "error", "-i",
            str(OBJECT_ROOT / artifact["object_key"]), "-vf", "format=rgb24,crop=1:1:10:70", "-frames:v", "1", "-f", "rawvideo", "pipe:1",
        ], capture_output=True, check=True).stdout[:3]
    rough_corner, final_corner = corner_rgb("video_rough"), corner_rgb("video_final")
    assert rough_corner[2] > 50 and final_corner[2] < 55 and rough_corner != final_corner


def test_unapproved_homemade_and_apple_substitutes_are_hard_blocked(client: TestClient, register, media_fixtures) -> None:
    """User quality gate: only upstream open-source, heavily tested adapters may produce output."""
    owner = register(tenant_name="M2 开源平替准入租户")
    f = create_fixture_run(client, owner, media_fixtures, title="平替禁用验证")
    final = drive_to_end(client, owner, f["run"]["id"], f["tenant_id"], approve=True)
    assert final["status"] == "blocked"
    n03 = next(t for t in final["tasks"] if t["stage_code"] == "N03")
    assert n03["status"] == "blocked" and n03["error_code"] == "stage_blocked"
    assert "community_oss_asr_or_subtitle_adapter_not_admitted" in n03["error_message"]
    for stage in ("N04", "N06", "N11", "N19"):
        task = next(t for t in final["tasks"] if t["stage_code"] == stage)
        assert task["status"] in {"pending", "skipped"}
    assert final["artifacts"] == []
    # No Apple-generated speech/vision artifact may be accepted by default execution.
    assert all("apple_" not in json.dumps(a) for a in final["artifacts"])
