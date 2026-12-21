from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from urllib.parse import urlparse
from datetime import timedelta
from pathlib import Path
from typing import Any, Dict, Optional

from sqlalchemy import or_, select, text

import app.platform.persistence.models  # noqa: F401 - register all FK target tables for standalone worker

from app.contexts.rights_governance.adapters.models import AuthorizationGrantModel
from app.contexts.rights_governance.domain.authorization import effective_grant_status
from app.contexts.workspace_assets.adapters.object_storage import LocalObjectStorage
from app.contexts.workspace_assets.adapters.persistence.workspace_models import WorkspaceAssetModel, WorkspaceAssetVersionModel, WorkspaceProjectModel, WorkspaceVideoModel, VideoSourceModel
from app.contexts.workflow_orchestration.adapters.media_renderer import render_timeline
from app.contexts.workflow_orchestration.adapters.cloud_llm import CloudLLMNotConfigured, deepseek_client
from app.contexts.workflow_orchestration.adapters.persistence.models import (
    StageAttemptModel, StageTaskModel, WorkflowArtifactModel, WorkflowDefinitionModel, WorkflowRevisionModel, WorkflowRunModel,
    ZeroCostAuthorizationModel,
)
from app.contexts.workflow_orchestration.adapters.service import REQUIRED_SCOPES, WorkflowService, workflow_service
from app.platform.messaging.outbox import append_outbox


def _free_narration(run_input: Dict[str, Any], title: str) -> str:
    """Free local copywriter alternative: explicit narration/transcript, else a concise script template."""
    explicit = str(run_input.get("narration") or run_input.get("transcript") or "").strip()
    if explicit:
        return explicit[:500]
    idea = str(run_input.get("idea") or run_input.get("theme") or title).strip()[:240]
    idea = idea.rstrip("。.!！?？；; ")
    return f"{idea}。用清晰节奏讲清重点，让每一屏都有价值。"


def _script_captions(text: str, duration: float) -> list[Dict[str, Any]]:
    """Free ASR alternative: burn captions whose text comes from the script and timing is proportional to screen duration."""
    pieces = [p.strip() for p in re.split(r"(?<=[。！？!?；;])", text) if p.strip()]
    if not pieces:
        pieces = [text.strip() or "云剪本地字幕"]
    pieces = pieces[:6]
    # Keep each card readable without depending on a downloaded model.
    lines: list[str] = []
    for piece in pieces:
        if len(piece) <= 22:
            lines.append(piece)
        else:
            lines.extend(piece[i:i + 22] for i in range(0, len(piece), 22))
    lines = lines[:8]
    total = max(0.1, float(duration))
    slot = total / len(lines)
    return [{"start": round(i * slot, 3), "end": round((i + 1) * slot, 3), "text": line} for i, line in enumerate(lines)]
from app.platform.persistence.context import tenant_session
from app.shared_kernel.clock import ensure_utc, utcnow
from app.shared_kernel.events import new_event
from app.shared_kernel.ids import new_id


class StageBlocked(RuntimeError):
    pass


class WorkflowWorker:
    def __init__(self, worker_id: str, service: Optional[WorkflowService] = None, storage: Optional[LocalObjectStorage] = None):
        self.worker_id = worker_id
        self.service = service or workflow_service
        self.storage = storage or LocalObjectStorage()

    def claim_next(self, tenant_id: str, lease_seconds: int = 60) -> Optional[Dict[str, Any]]:
        now = utcnow()
        with tenant_session(tenant_id, None) as session:
            stmt = select(StageTaskModel).where(
                StageTaskModel.tenant_id == tenant_id,
                or_((StageTaskModel.status == "queued") & (StageTaskModel.available_at <= now),
                    (StageTaskModel.status == "running") & (StageTaskModel.lease_expires_at < now)),
            ).order_by(StageTaskModel.available_at, StageTaskModel.created_at).with_for_update(skip_locked=True).limit(1)
            task = session.scalar(stmt)
            if task is None:
                return None
            run = session.scalar(select(WorkflowRunModel).where(WorkflowRunModel.id == task.run_id).with_for_update())
            if run is None or run.status == "cancelled" or run.current_revision != task.input_revision:
                task.status = "cancelled" if run and run.status == "cancelled" else "skipped"
                task.updated_at = now
                session.flush()
                return None
            previous = session.scalar(select(StageAttemptModel).where(StageAttemptModel.task_id == task.id, StageAttemptModel.attempt_no == task.attempt, StageAttemptModel.status == "running"))
            if task.status == "running" and task.lease_expires_at is not None and ensure_utc(task.lease_expires_at) < now:
                if previous:
                    previous.status = "lease_expired"
                    previous.error_message = "lease expired; fenced by a newer worker"
                    previous.completed_at = now
                if task.attempt >= task.max_attempts:
                    task.status = "failed"
                    task.error_code = "lease_attempts_exhausted"
                    task.error_message = "租约过期且达到最大尝试次数"
                    task.completed_at = now
                    task.updated_at = now
                    run.status = "failed"
                    run.error_message = task.error_message
                    run.completed_at = now
                    session.flush()
                    return None
            task.attempt += 1
            task.lease_token += 1
            task.status = "running"
            task.lease_owner = self.worker_id
            task.lease_expires_at = now + timedelta(seconds=lease_seconds)
            task.heartbeat_at = now
            task.started_at = task.started_at or now
            task.updated_at = now
            task.error_code = None
            task.error_message = None
            if run.status in {"queued", "waiting_review"}:
                run.status = "running"
                run.started_at = run.started_at or now
                run.updated_at = now
            attempt = StageAttemptModel(
                id=new_id(), tenant_id=tenant_id, task_id=task.id, attempt_no=task.attempt,
                worker_id=self.worker_id, lease_token=task.lease_token, status="running",
                output_json={}, error_message=None, started_at=now, billable=False, amount_fen=0,
            )
            session.add(attempt)
            session.flush()
            return {"task_id": task.id, "attempt_id": attempt.id, "run_id": run.id, "video_id": run.video_id,
                    "project_id": run.project_id, "created_by": run.created_by, "revision_id": task.revision_id,
                    "stage_code": task.stage_code, "node_key": task.node_key, "attempt_no": task.attempt,
                    "lease_token": task.lease_token, "input_json": task.input_json, "run_title": run.title,
                    "definition_id": run.definition_id, "definition_version": run.definition_version}

    def _authorize_zero_cost(self, tenant_id: str, task_id: str, attempt_id: str, attempt_no: int, budget_id: str, stage: str, provider: str) -> str:
        now = utcnow()
        with tenant_session(tenant_id, None) as session:
            row = ZeroCostAuthorizationModel(id=new_id(), tenant_id=tenant_id, budget_id=budget_id,
                                             run_id=session.scalar(select(WorkflowRunModel.id).join(StageTaskModel, StageTaskModel.run_id == WorkflowRunModel.id).where(StageTaskModel.id == task_id)),
                                             task_id=task_id, attempt_no=attempt_no, stage_key=stage,
                                             provider=provider, model="local-zero-cost", amount_fen=0,
                                             status="authorized", created_at=now, updated_at=now)
            session.add(row)
            session.flush()
            return row.id

    def _finish_zero_cost(self, tenant_id: str, hold_id: str, status: str, reason: Optional[str] = None) -> None:
        with tenant_session(tenant_id, None) as session:
            row = session.scalar(select(ZeroCostAuthorizationModel).where(ZeroCostAuthorizationModel.id == hold_id).with_for_update())
            if row:
                row.status = status
                row.reason = reason
                row.updated_at = utcnow()

    def _authorize_assets(self, tenant_id: str, run_id: str, video_id: str) -> list[dict]:
        now = utcnow()
        with tenant_session(tenant_id, None) as session:
            run = session.scalar(select(WorkflowRunModel).where(WorkflowRunModel.id == run_id))
            timeline = (run.input_json or {}).get("timeline", {})
            overrides = timeline.get("items", {}) if isinstance(timeline, dict) else {}
            rows = session.execute(select(VideoSourceModel, WorkspaceAssetModel, WorkspaceAssetVersionModel)
                .join(WorkspaceAssetModel, WorkspaceAssetModel.id == VideoSourceModel.asset_id)
                .join(WorkspaceAssetVersionModel, WorkspaceAssetVersionModel.id == VideoSourceModel.asset_version_id)
                .where(VideoSourceModel.video_id == video_id).order_by(VideoSourceModel.sort_order)).all()
            missing = []
            result = []
            for source, asset, version in rows:
                grants = session.scalars(select(AuthorizationGrantModel).where(
                    AuthorizationGrantModel.asset_id == asset.id,
                    AuthorizationGrantModel.asset_version_id == version.id)).all()
                covered: set[str] = set()
                for grant in grants:
                    if effective_grant_status(revoked=grant.status == "revoked", valid_from=grant.valid_from, valid_until=grant.valid_until, now=now) == "active":
                        covered.update(grant.scopes or [])
                lacking = sorted(REQUIRED_SCOPES - covered)
                if lacking:
                    missing.append({"asset_id": asset.id, "version_id": version.id, "lacking": lacking})
                override = overrides.get(source.id, {}) if isinstance(overrides, dict) else {}
                result.append({"asset_id": asset.id, "version_id": version.id, "kind": version.kind,
                               "role": source.role, "path": self.storage.resolve(version.object_key),
                               "duration": override.get("duration", version.media_metadata.get("duration_seconds") or 3.0),
                               "title": override.get("title", asset.name), "volume": override.get("volume", 1.0),
                               "filters": override.get("filters", {}), "transform": override.get("transform", {}),
                               "fade_in": override.get("fade_in", 0.0), "fade_out": override.get("fade_out", 0.0),
                               "matte_background": override.get("matte_background", timeline.get("matte_background", "0x071426")),
                               "loop": override.get("loop", source.role == "music")})
            if missing:
                raise StageBlocked("rights_missing: " + json.dumps(missing, ensure_ascii=False))
            return result

    def _render(self, data: Dict[str, Any]) -> tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
        tenant_id, run_id = data["tenant_id"], data["run_id"]
        sources = self._authorize_assets(tenant_id, run_id, data["video_id"])
        # Generated narration is a first-class input to rough/final rendering when no
        # user-supplied voiceover source is present. It remains traceable as a generated artifact.
        if not any(s.get("role") == "voiceover" for s in sources):
            with tenant_session(tenant_id, None) as session:
                tts_artifact = session.scalar(select(WorkflowArtifactModel).where(
                    WorkflowArtifactModel.run_id == run_id,
                    WorkflowArtifactModel.revision_id == data["revision_id"],
                    WorkflowArtifactModel.kind == "audio_tts",
                ).order_by(WorkflowArtifactModel.created_at.desc()))
                if tts_artifact is not None:
                    sources.append({
                        "asset_id": tts_artifact.id, "version_id": tts_artifact.id,
                        "kind": "audio", "role": "voiceover", "generated": True,
                        "artifact_kind": "audio_tts", "path": self.storage.resolve(tts_artifact.object_key),
                        "duration": 3.0, "title": "", "volume": 1.0, "filters": {}, "transform": {},
                        "fade_in": 0.05, "fade_out": 0.1, "loop": True,
                    })
        # A matte produced earlier in this same immutable revision is consumed by the
        # final render (N12), never by the rough render that precedes its generation.
        with tenant_session(tenant_id, None) as session:
            matte_rows = list(session.scalars(select(WorkflowArtifactModel).where(
                WorkflowArtifactModel.run_id == run_id,
                WorkflowArtifactModel.revision_id == data["revision_id"],
                WorkflowArtifactModel.kind == "image_matte",
            ).order_by(WorkflowArtifactModel.created_at.desc())))
        for source in sources:
            if source.get("kind") != "image":
                continue
            matte = next((row for row in matte_rows if (row.metadata_json or {}).get("source_version_id") == source.get("version_id")), None)
            if matte is not None:
                source["matte_path"] = str(self.storage.resolve(matte.object_key))
                source["applied_matte_artifact_id"] = matte.id
        with tenant_session(tenant_id, None) as session:
            run = session.scalar(select(WorkflowRunModel).where(WorkflowRunModel.id == run_id))
            video = session.scalar(select(WorkspaceVideoModel).where(WorkspaceVideoModel.id == data["video_id"]))
            timeline = dict((run.input_json or {}).get("timeline", {}))
            timeline.setdefault("aspect_ratio", video.aspect_ratio)
            timeline.setdefault("duration_seconds", video.target_duration_seconds or 180)
            if data["stage_code"] == "N09":
                timeline.setdefault("width", 540 if video.aspect_ratio != "16:9" else 960)
                timeline.setdefault("height", 960 if video.aspect_ratio == "9:16" else 540)
            planned_seconds = 0.0
            cap_seconds = float(timeline.get("duration_seconds", 180))
            for source in sources:
                if source.get("kind") in {"image", "video"} and source.get("role", "visual") in {"visual", "image", "video"}:
                    piece = max(0.1, min(float(source.get("duration", 3.0)), 60.0, max(0.0, cap_seconds - planned_seconds)))
                    if piece > 0.05:
                        planned_seconds += piece
            if planned_seconds <= 0.05:
                planned_seconds = cap_seconds
            timeline["subtitles"] = _script_captions(_free_narration((run.input_json or {}).get("run_input", {}), run.title), planned_seconds)
            timeline["subtitle_policy"] = "script_driven_proportional_no_asr"
            audio_paths = [s["role"] for s in sources if s["role"] in {"voiceover", "music"}]
            tmp_dir = Path(tempfile.mkdtemp(prefix="workflow-render-"))
            output = tmp_dir / f"{data['stage_code'].lower()}.mp4"
            try:
                metadata = render_timeline(sources, timeline, output)
                digest = hashlib.sha256(output.read_bytes()).hexdigest()
                size = output.stat().st_size
                artifact_id = new_id()
                object_key = f"tenants/{tenant_id}/workflow/{run_id}/{data['stage_code']}/{artifact_id}.mp4"
                self.storage.commit_temp(output, object_key)
                metadata.update({"rendered_from_assets": [{"asset_id": s["asset_id"], "version_id": s["version_id"], "role": s["role"],
                                                               "generated": bool(s.get("generated", False)),
                                                               "matte_applied": bool(s.get("matte_path")),
                                                               "matte_artifact_id": s.get("applied_matte_artifact_id")} for s in sources],
                                 "audio_roles": audio_paths, "mode": "rough" if data["stage_code"] == "N09" else "final"})
                return metadata, {"id": artifact_id, "kind": "video_rough" if data["stage_code"] == "N09" else "video_final",
                                  "name": output.name, "mime_type": "video/mp4", "object_key": object_key,
                                  "size_bytes": size, "sha256": digest, "metadata_json": metadata}
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)

    def _execute(self, data: Dict[str, Any]) -> tuple[Dict[str, Any], Optional[Dict[str, Any]], str]:
        node = data["input_json"].get("node", {})
        kind = node.get("kind", "stage")
        if kind == "python":
            return self._run_python_node(node, data), None, "python_subprocess"
        if kind in {"http", "webhook"}:
            return self._run_http_node(node, data), None, "loopback_http"
        code = data["stage_code"]
        run_input = data["input_json"].get("run_input", {})
        # Quality gate after user correction: homemade templates/heuristics and Apple system
        # frameworks are NOT accepted substitutes. Keep old branches unreachable until an
        # upstream open-source model/version passes provenance + evaluation admission.
        quarantined = {
            "N03": "community_oss_asr_or_subtitle_adapter_not_admitted",
            "N06": "community_oss_tts_model_not_admitted",
            "N11": "community_oss_editing_model_not_admitted",
        }
        if code in quarantined:
            raise StageBlocked(quarantined[code] + ": no upstream-validated open-source adapter has passed the acceptance suite")
        if code == "N01":
            return {"summary": run_input, "engine": "user_input"}, None, "local_input"
        if code == "N02":
            return {"remote_urls": [], "local_only": True, "engine": "local_only"}, None, "local_parser"
        if code == "N03":
            text = _free_narration(run_input, data["run_title"])
            return {"transcript": text, "engine": "local_script_aligner", "free_local_alternative": True,
                    "substitutes": "third_party_asr", "asr_performed": False,
                    "caption_source": "user_transcript" if run_input.get("transcript") else "script_text",
                    "caption_policy": "proportional_to_screen_duration", "model_status": "not_used_free_alternative"}, None, "local_script_aligner"
        if code == "N04":
            title = data["run_title"]
            idea = str(run_input.get("idea") or run_input.get("theme") or title)[:1000]
            try:
                result = deepseek_client.complete(
                    "你是短视频文案助手。只返回JSON对象，字段 title(string)、narration(string, 80-180个中文字符)、hook(string)、cta(string)、keywords(string数组,3-5项)。不要虚构事实，不要输出Markdown。",
                    f"标题：{title}\n创意：{idea}",
                )
            except CloudLLMNotConfigured as exc:
                raise StageBlocked("cloud_llm_not_configured: set DEEPSEEK_API_KEY in the worker environment") from exc
            script = result["data"]
            if not isinstance(script.get("narration"), str) or not script["narration"].strip():
                raise RuntimeError("deepseek_script_missing_narration")
            script.setdefault("title", title)
            script.setdefault("keywords", [])
            return {"script": script, "engine": "deepseek_official_api", "provider": result["provider"],
                    "model": result["model"], "usage": result["usage"], "external_network": True,
                    "generated_by_neural_model": True, "model_status": "cloud_api_generated"}, None, "deepseek_official_api"
        if code == "N06":
            helper = Path(__file__).resolve().parents[5] / ".tools" / "bin" / "cloudcut-tts"
            if not helper.is_file():
                return {"audio_generated": False, "engine": "apple_tts_helper_not_built"}, None, "local_rule"
            text_value = _free_narration(run_input, data["run_title"])
            text_value = str(text_value).strip()[:500] or "云剪本地语音合成"
            tmp_dir = Path(tempfile.mkdtemp(prefix="workflow-tts-"))
            output = tmp_dir / "speech.wav"
            try:
                completed = subprocess.run([str(helper), text_value, str(output), "zh-CN"], capture_output=True, text=True, timeout=30, check=False)
                if completed.returncode != 0 or not output.is_file() or output.stat().st_size <= 44:
                    raise RuntimeError("apple_tts_failed: " + (completed.stderr or "")[-500:])
                engine_info = json.loads(completed.stdout)
                digest = hashlib.sha256(output.read_bytes()).hexdigest()
                size = output.stat().st_size
                artifact_id = new_id()
                object_key = f"tenants/{data['tenant_id']}/workflow/{data['run_id']}/N06/{artifact_id}.wav"
                self.storage.commit_temp(output, object_key)
                metadata = {**engine_info, "text_preview": text_value[:120], "text_length": len(text_value)}
                return {"audio_generated": True, "engine": "apple_avspeech_local", "voice": engine_info.get("voice"),
                        "artifact_id": artifact_id, "language": "zh-CN"}, {
                    "id": artifact_id, "kind": "audio_tts", "name": "speech.wav", "mime_type": "audio/wav",
                    "object_key": object_key, "size_bytes": size, "sha256": digest, "metadata_json": metadata,
                }, "apple_avspeech_local"
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)
        if code == "N07":
            return {"prepared_assets": [s["asset_id"] for s in run_input.get("sources", [])], "engine": "local_input"}, None, "local_rule"
        if code == "N08":
            return {"route": "local_ffmpeg", "engine": "local_router"}, None, "local_rule"
        if code in {"N09", "N12"}:
            output, artifact = self._render(data)
            return output, artifact, "local_ffmpeg"
        if code == "N11":
            helper = Path(__file__).resolve().parents[5] / ".tools" / "bin" / "cloudcut-vision"
            if not helper.is_file():
                return {"smart_edit": "use_user_timeline", "engine": "local_timeline_router",
                        "vision_status": "helper_not_built"}, None, "local_rule"
            sources = self._authorize_assets(data["tenant_id"], data["run_id"], data["video_id"])
            visual = next((s for s in sources if s.get("kind") == "image"), None)
            if visual is None:
                return {"smart_edit": "use_user_timeline", "engine": "local_timeline_router",
                        "vision_status": "no_image_source"}, None, "local_rule"
            completed = subprocess.run([str(helper), "analyze", str(visual["path"])], capture_output=True, text=True, timeout=30, check=False)
            if completed.returncode != 0:
                raise RuntimeError("apple_vision_failed: " + completed.stderr[-500:])
            analysis = json.loads(completed.stdout)
            matte_info = None
            output = {"smart_edit": "vision_saliency_reframe", "vision": analysis,
                      "suggested_crop": analysis.get("focus_box"), "engine": "apple_vision_local"}
            tmp_dir = Path(tempfile.mkdtemp(prefix="workflow-matte-"))
            try:
                mask_path = tmp_dir / "foreground-mask.png"
                matte = subprocess.run([str(helper), "matte", str(visual["path"]), str(mask_path)],
                                       capture_output=True, text=True, timeout=30, check=False)
                if matte.returncode == 0 and mask_path.is_file():
                    matte_meta = json.loads(matte.stdout)
                    digest = hashlib.sha256(mask_path.read_bytes()).hexdigest()
                    size = mask_path.stat().st_size
                    artifact_id = new_id()
                    object_key = f"tenants/{data['tenant_id']}/workflow/{data['run_id']}/N11/{artifact_id}.png"
                    self.storage.commit_temp(mask_path, object_key)
                    matte_meta.update({"source_asset_id": visual["asset_id"], "source_version_id": visual["version_id"],
                                       "matte_png_sha256": digest})
                    matte_info = {"id": artifact_id, "kind": "image_matte", "name": "foreground-mask.png",
                                  "mime_type": "image/png", "object_key": object_key, "size_bytes": size,
                                  "sha256": digest, "metadata_json": matte_meta}
                    output["matte_status"] = "created"
                    output["matte_artifact_id"] = artifact_id
                elif matte.returncode in {5, 6}:
                    output["matte_status"] = "foreground_instance_mask_unavailable"
                else:
                    raise RuntimeError("apple_vision_matte_failed: " + matte.stderr[-500:])
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)
            return output, matte_info, "apple_vision"
        if code == "N14":
            return {"archived": True, "local_object_storage": True}, None, "local_rule"
        if code == "N16":
            return {"dry_run_schedule": run_input.get("scheduled_at"), "external_network": False}, None, "dry_run"
        if code == "N17":
            return {"outcome": "dry_run_succeeded", "external_network": False, "platform_call": False}, None, "dry_run"
        if code == "N18":
            return {"metrics": {"views": 0, "engagement": 0, "simulated": True}, "engine": "dry_run"}, None, "dry_run"
        if code == "N19":
            metrics = run_input.get("metrics") or {"views": 0, "engagement": 0, "simulated": True}
            try:
                result = deepseek_client.complete(
                    "你是短视频数据复盘助手。只返回JSON对象：strategy(string), recommendations(string数组，2-5条可执行建议)。若指标为0或模拟值，必须明确先获取真实数据，不夸大因果。不要输出Markdown。",
                    "指标：" + json.dumps(metrics, ensure_ascii=False) + "\n主题：" + str(run_input.get("idea") or data["run_title"]),
                    temperature=0.2,
                )
            except CloudLLMNotConfigured as exc:
                raise StageBlocked("cloud_llm_not_configured: set DEEPSEEK_API_KEY in the worker environment") from exc
            advice = result["data"]
            if not isinstance(advice.get("recommendations"), list) or not advice["recommendations"]:
                raise RuntimeError("deepseek_strategy_missing_recommendations")
            return {"strategy": str(advice.get("strategy", advice["recommendations"][0])), "recommendations": advice["recommendations"],
                    "engine": "deepseek_official_api", "provider": result["provider"], "model": result["model"],
                    "usage": result["usage"], "external_network": True, "generated_by_neural_model": True,
                    "model_status": "cloud_api_generated", "input_metrics": metrics}, None, "deepseek_official_api"
        return {"passthrough": True, "stage": code}, None, "local_rule"

    def _run_python_node(self, node: Dict[str, Any], data: Dict[str, Any]) -> Dict[str, Any]:
        code_text = str(node.get("code", ""))
        if not code_text.strip() or len(code_text) > 20000:
            raise RuntimeError("python_node_code_invalid_or_too_large")
        timeout = min(15, max(1, int(node.get("timeout_seconds", 10))))
        map_cfg = node.get("map")
        if isinstance(map_cfg, dict):
            key = str(map_cfg.get("items_key", "items"))
            values = data["input_json"].get("run_input", {}).get(key, [])
            if not isinstance(values, list) or len(values) > 100:
                raise RuntimeError("map_node_requires_bounded_list")
            items = values
            count = len(items)
        else:
            items = []
            count = max(1, min(100, int((node.get("loop") or {}).get("count", 1))))
        payload = {"node_id": node.get("id"), "run_id": data["run_id"],
                   "input": data["input_json"].get("run_input", {})}
        results = []
        for iteration in range(count):
            temp_dir = tempfile.mkdtemp(prefix="workflow-python-")
            try:
                env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": temp_dir,
                       "TMPDIR": temp_dir, "PYTHONIOENCODING": "utf-8", "PYTHONNOUSERSITE": "1",
                       "LC_ALL": "en_US.UTF-8"}
                completed = subprocess.run(
                    [sys.executable, "-I", "-S", "-c", code_text],
                    input=json.dumps({**payload, "iteration": iteration + 1, **({"item": items[iteration]} if items else {})}, ensure_ascii=False),
                    cwd=temp_dir, env=env, capture_output=True, text=True, timeout=timeout, check=False,
                )
                if completed.returncode != 0:
                    raise RuntimeError(f"python_node_failed: {completed.stderr[-500:]}")
                if len(completed.stdout) > 1_000_000:
                    raise RuntimeError("python_node_output_too_large")
                parsed = json.loads(completed.stdout.strip() or "{}")
                if not isinstance(parsed, dict):
                    raise RuntimeError("python_node_must_output_json_object")
                results.append(parsed)
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError("python_node_timeout") from exc
            except json.JSONDecodeError as exc:
                raise RuntimeError("python_node_output_not_json") from exc
            finally:
                shutil.rmtree(temp_dir, ignore_errors=True)
        if not items:
            mapped = results[0] if count == 1 else results
        else:
            mapped = results
        return {"result": mapped, "iterations": count,
                "engine": "python_isolated_subprocess", "env_allowlist": True}

    def _run_http_node(self, node: Dict[str, Any], data: Dict[str, Any]) -> Dict[str, Any]:
        url = str(node.get("url", ""))
        if urlparse(url).hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise RuntimeError("http_node_loopback_only")
        timeout = min(15, max(1, int(node.get("timeout_seconds", 10))))
        map_cfg = node.get("map")
        if isinstance(map_cfg, dict):
            key = str(map_cfg.get("items_key", "items"))
            values = data["input_json"].get("run_input", {}).get(key, [])
            if not isinstance(values, list) or len(values) > 100:
                raise RuntimeError("map_node_requires_bounded_list")
            items = values
            count = len(items)
        else:
            items = []
            count = max(1, min(100, int((node.get("loop") or {}).get("count", 1))))
        results = []
        for iteration in range(count):
            body = json.dumps({"node_id": node.get("id"), "run_id": data["run_id"],
                               "iteration": iteration + 1, **({"item": items[iteration]} if items else {}),
                               "input": data["input_json"].get("run_input", {})}).encode("utf-8")
            request = urllib.request.Request(url, data=body, method=str(node.get("method", "POST")).upper(),
                headers={"Content-Type": "application/json", **{str(k): str(v) for k, v in (node.get("headers") or {}).items()}})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read(1_000_001)
                if len(raw) > 1_000_000:
                    raise RuntimeError("http_node_response_too_large")
                text = raw.decode("utf-8", errors="replace")
                try:
                    parsed = json.loads(text)
                except json.JSONDecodeError:
                    parsed = text
                results.append({"status": response.status, "body": parsed})
        if not items:
            mapped = results[0] if count == 1 else results
        else:
            mapped = results
        return {"result": mapped, "iterations": count, "engine": "loopback_http"}

    def process(self, data: Dict[str, Any]) -> bool:
        """Execute one leased task. Returns True when completed/waiting, False on failure/blocked."""
        tenant_id = data["tenant_id"]
        now = utcnow()
        with tenant_session(tenant_id, None) as session:
            task = session.scalar(select(StageTaskModel).where(StageTaskModel.id == data["task_id"]))
            run = session.scalar(select(WorkflowRunModel).where(WorkflowRunModel.id == data["run_id"]))
            video = session.scalar(select(WorkspaceVideoModel).where(WorkspaceVideoModel.id == data["video_id"]))
            if task is None or run is None or video is None:
                return False
            budget_id = str(session.scalar(text("SELECT id FROM video_budgets WHERE video_id=:video AND tenant_id=:tenant"), {"video": data["video_id"], "tenant": tenant_id}))
        hold_id = self._authorize_zero_cost(tenant_id, data["task_id"], data["attempt_id"], data["attempt_no"], budget_id, data["stage_code"], data["stage_code"])
        try:
            with tenant_session(tenant_id, None) as session:
                task = session.scalar(select(StageTaskModel).where(StageTaskModel.id == data["task_id"]))
                node = (task.input_json or {}).get("node", {}) if task else {}
            gate = bool(node.get("gate")) and data["stage_code"] in {"N05", "N10", "N13", "N15"}
            if gate:
                output, artifact_info, provider = {"gate": data["stage_code"], "waiting_review": True}, None, "human_gate"
            else:
                output, artifact_info, provider = self._execute({**data, "tenant_id": tenant_id})
            with tenant_session(tenant_id, None) as session:
                task = session.scalar(select(StageTaskModel).where(StageTaskModel.id == data["task_id"]).with_for_update())
                run = session.scalar(select(WorkflowRunModel).where(WorkflowRunModel.id == data["run_id"]).with_for_update())
                attempt = session.scalar(select(StageAttemptModel).where(StageAttemptModel.id == data["attempt_id"]))
                if task is None or run is None or attempt is None or task.status != "running" or task.lease_owner != self.worker_id or task.lease_token != data["lease_token"] or run.status == "cancelled":
                    if attempt and attempt.status == "running":
                        attempt.status = "fenced"
                        attempt.completed_at = now
                    session.flush()
                    self._finish_zero_cost(tenant_id, hold_id, "released", "fenced_or_cancelled")
                    return False
                artifact_id = None
                if artifact_info is not None:
                    artifact_id = artifact_info.pop("id")
                    artifact = WorkflowArtifactModel(id=artifact_id, tenant_id=tenant_id, run_id=run.id,
                        revision_id=task.revision_id, task_id=task.id, attempt_id=attempt.id, created_at=now, **artifact_info)
                    session.add(artifact)
                    output = {**output, "artifact_id": artifact.id, "artifact_kind": artifact.kind}
                task.status = "waiting_review" if gate else "succeeded"
                task.output_json = output
                task.completed_at = None if gate else now
                task.lease_owner = None
                task.lease_expires_at = None
                task.heartbeat_at = now
                task.updated_at = now
                attempt.status = "waiting_review" if gate else "succeeded"
                attempt.output_json = output
                attempt.completed_at = now
                attempt.budget_hold_id = hold_id
                run.status = "waiting_review" if gate else "running"
                run.updated_at = now
                revision = session.scalar(select(WorkflowRevisionModel).where(WorkflowRevisionModel.id == task.revision_id))
                definition = session.scalar(select(WorkflowDefinitionModel).where(WorkflowDefinitionModel.id == run.definition_id))
                self.service.enqueue_ready(session, run, revision, definition)
                remaining = list(session.scalars(select(StageTaskModel).where(StageTaskModel.run_id == run.id, StageTaskModel.revision_id == revision.id)))
                if not gate and not any(t.status in {"pending", "queued", "running", "waiting_review"} for t in remaining):
                    run.status = "succeeded"
                    run.completed_at = now
                    run.updated_at = now
                    append_outbox(session, new_event("WorkflowRunSucceeded", "WorkflowRun", run.id, run.version, tenant_id, {"revision": revision.revision_number}))
                append_outbox(session, new_event("StageTaskFinished", "StageTask", task.id, task.attempt, tenant_id,
                                                 {"status": task.status, "stage_code": task.stage_code, "artifact_id": artifact_id}))
                session.flush()
            self._finish_zero_cost(tenant_id, hold_id, "settled")
            return True
        except StageBlocked as exc:
            return self._fail(data, "stage_blocked", str(exc), hold_id, blocked=True)
        except Exception as exc:  # noqa: BLE001 - every failure must become a durable receipt
            return self._fail(data, "stage_failed", str(exc), hold_id, blocked=False)

    def _fail(self, data: Dict[str, Any], code: str, message: str, hold_id: str, *, blocked: bool) -> bool:
        tenant_id = data["tenant_id"]; now = utcnow()
        with tenant_session(tenant_id, None) as session:
            task = session.scalar(select(StageTaskModel).where(StageTaskModel.id == data["task_id"]).with_for_update())
            run = session.scalar(select(WorkflowRunModel).where(WorkflowRunModel.id == data["run_id"]).with_for_update())
            attempt = session.scalar(select(StageAttemptModel).where(StageAttemptModel.id == data["attempt_id"]))
            if task is None or run is None or attempt is None or task.lease_token != data["lease_token"] or task.status != "running":
                self._finish_zero_cost(tenant_id, hold_id, "released", "fenced_failure")
                return False
            retryable = not blocked and task.attempt < task.max_attempts
            attempt.status = "failed" if retryable or not blocked else "blocked"
            attempt.error_message = message[:4000]
            attempt.completed_at = now
            attempt.budget_hold_id = hold_id
            task.error_code = code
            task.error_message = message[:4000]
            task.lease_owner = None
            task.lease_expires_at = None
            task.updated_at = now
            if retryable:
                task.status = "queued"
                task.available_at = now + timedelta(seconds=min(30, 2 ** task.attempt))
                task.error_code = code
            else:
                task.status = "blocked" if blocked else "failed"
                task.completed_at = now
                revision = session.scalar(select(WorkflowRevisionModel).where(WorkflowRevisionModel.id == task.revision_id))
                definition = session.scalar(select(WorkflowDefinitionModel).where(WorkflowDefinitionModel.id == run.definition_id))
                # Give explicit on_failure edges a chance to recover before declaring the run terminal.
                run.status = "running"
                run.updated_at = now
                self.service.enqueue_ready(session, run, revision, definition)
                tasks = list(session.scalars(select(StageTaskModel).where(StageTaskModel.run_id == run.id, StageTaskModel.revision_id == revision.id)))
                if any(t.status in {"queued", "running", "waiting_review"} for t in tasks):
                    run.status = "waiting_review" if any(t.status == "waiting_review" for t in tasks) else "running"
                    run.completed_at = None
                else:
                    run.status = "blocked" if blocked else "failed"
                    run.error_message = message[:4000]
                    run.completed_at = now
            run.updated_at = now
            session.flush()
        self._finish_zero_cost(tenant_id, hold_id, "blocked" if blocked else "released", message[:500])
        return False

    def drain(self, tenant_id: str, max_tasks: int = 100) -> int:
        processed = 0
        while processed < max_tasks:
            data = self.claim_next(tenant_id)
            if data is None:
                break
            data["tenant_id"] = tenant_id
            self.process(data)
            processed += 1
        return processed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tenant-id", required=True)
    parser.add_argument("--worker-id", default=f"worker-{os.getpid()}")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--max-tasks", type=int, default=100)
    args = parser.parse_args()
    worker = WorkflowWorker(args.worker_id)
    if args.once:
        print(json.dumps({"processed": worker.drain(args.tenant_id, args.max_tasks)}))
        return
    while True:
        processed = worker.drain(args.tenant_id, args.max_tasks)
        if not processed:
            time.sleep(1.0)


if __name__ == "__main__":
    main()
