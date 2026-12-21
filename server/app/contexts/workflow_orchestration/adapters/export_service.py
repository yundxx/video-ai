from __future__ import annotations

import hashlib
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from sqlalchemy import select

from app.config import get_settings
from app.contexts.workspace_assets.adapters.object_storage import LocalObjectStorage
from app.contexts.workspace_assets.adapters.persistence.workspace_models import WorkspaceProjectModel
from app.contexts.workspace_assets.domain.workspace import can_manage_project
from app.contexts.workflow_orchestration.adapters.persistence.models import WorkflowArtifactModel, WorkflowRunModel
from app.contexts.workflow_orchestration.adapters.service import _iso
from app.platform.persistence.context import tenant_session
from app.shared_kernel.clock import ensure_utc, utcnow
from app.shared_kernel.errors import AuthorizationError, ConflictError, NotFoundError, ValidationError
from app.shared_kernel.ids import new_id
from app.shared_kernel.principal import AuthContext

FORMATS = {
    "gif": ("gif", "image/gif", ["-an", "-vf", "fps=10,scale=320:-1:flags=lanczos", "-loop", "0"]),
    "webp": ("webp", "image/webp", ["-an", "-vf", "fps=10,scale=320:-1", "-loop", "0", "-c:v", "libwebp_anim", "-q:v", "72"]),
    "wav": ("wav", "audio/wav", ["-vn", "-c:a", "pcm_s16le"]),
    "mp3": ("mp3", "audio/mpeg", ["-vn", "-c:a", "libmp3lame", "-b:a", "128k"]),
}


class ExportService:
    def export(self, principal: AuthContext, artifact_id: str, formats: List[str]) -> Dict[str, Any]:
        clean = list(dict.fromkeys(str(item).lower() for item in formats))
        if not clean or len(clean) > 4 or any(item not in FORMATS for item in clean):
            raise ValidationError("导出格式仅支持 gif/webp/wav/mp3，且至少选择一种", code="invalid_export_formats")
        settings = get_settings()
        storage = LocalObjectStorage()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            source = session.scalar(select(WorkflowArtifactModel).where(WorkflowArtifactModel.id == artifact_id, WorkflowArtifactModel.tenant_id == principal.tenant_id))
            if source is None or source.kind != "video_final":
                raise NotFoundError("最终成片产物不存在", code="workflow_artifact_not_found")
            run = session.scalar(select(WorkflowRunModel).where(WorkflowRunModel.id == source.run_id))
            project = session.scalar(select(WorkspaceProjectModel).where(WorkspaceProjectModel.id == run.project_id)) if run else None
            if run is None or project is None or (principal.role == "creator" and project.created_by != principal.user_id):
                raise NotFoundError("最终成片产物不存在", code="workflow_artifact_not_found")
            if not can_manage_project(principal.role, principal.user_id, project.created_by):
                raise AuthorizationError("当前角色不能导出成片", code="workflow_export_forbidden")
            if run.status != "succeeded":
                raise ConflictError("只有成功完成的运行可导出", code="workflow_not_succeeded")
            source_path = storage.resolve(source.object_key)
            source_key = source.object_key
            source_task = source.task_id
            source_revision = source.revision_id
            source_attempt = source.attempt_id
            source_run = source.run_id
            source_sha = source.sha256
        results = []
        for fmt in clean:
            ext, mime, options = FORMATS[fmt]
            temp_dir = Path(tempfile.mkdtemp(prefix="workflow-export-"))
            try:
                temp_output = temp_dir / f"export.{ext}"
                completed = subprocess.run(
                    [settings.ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y", "-i", str(source_path), *options, str(temp_output)],
                    capture_output=True, text=True, timeout=120, check=False,
                )
                if completed.returncode != 0 or not temp_output.is_file() or temp_output.stat().st_size <= 0:
                    raise RuntimeError(f"ffmpeg_{fmt}_export_failed: {(completed.stderr or '')[-800:]}")
                digest = hashlib.sha256(temp_output.read_bytes()).hexdigest()
                size = temp_output.stat().st_size
                artifact_id_new = new_id()
                object_key = f"tenants/{principal.tenant_id}/workflow/{source_run}/exports/{artifact_id_new}.{ext}"
                storage.commit_temp(temp_output, object_key)
                metadata = {"source_artifact_id": artifact_id, "source_sha256": source_sha, "format": fmt,
                            "derived": True, "external_network": False}
                now = ensure_utc(utcnow())
                with tenant_session(principal.tenant_id, principal.user_id) as session:
                    row = WorkflowArtifactModel(
                        id=artifact_id_new, tenant_id=principal.tenant_id, run_id=source_run,
                        revision_id=source_revision, task_id=source_task, attempt_id=source_attempt,
                        kind=f"export_{fmt}", name=f"final.{fmt}", mime_type=mime,
                        object_key=object_key, size_bytes=size, sha256=digest,
                        metadata_json=metadata, created_at=now,
                    )
                    session.add(row)
                    session.flush()
                    results.append({"id": row.id, "kind": row.kind, "name": row.name, "mime_type": mime,
                                    "object_key": object_key, "size_bytes": size, "sha256": digest,
                                    "metadata_json": metadata, "created_at": _iso(now)})
            finally:
                shutil.rmtree(temp_dir, ignore_errors=True)
        return {"source_artifact_id": artifact_id, "exports": results}

    def export_variants(self, principal: AuthContext, artifact_id: str, variants: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not variants or len(variants) > 4:
            raise ValidationError("批量变体需 1..4 项", code="invalid_variant_count")
        clean = []
        for item in variants:
            label = str(item.get("label", "variant")).strip()[:32] or "variant"
            width, height = int(item.get("width", 0)), int(item.get("height", 0))
            fps = int(item.get("fps", 30))
            if width < 16 or height < 16 or width > 1920 or height > 1920 or width % 2 or height % 2:
                raise ValidationError("变体宽高必须为偶数且在 16..1920 范围", code="invalid_variant_dimensions")
            if fps not in {24, 25, 30, 60}:
                raise ValidationError("变体 fps 仅支持 24/25/30/60", code="invalid_variant_fps")
            clean.append({"label": label, "width": width, "height": height, "fps": fps})
        settings = get_settings()
        storage = LocalObjectStorage()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            source = session.scalar(select(WorkflowArtifactModel).where(WorkflowArtifactModel.id == artifact_id, WorkflowArtifactModel.tenant_id == principal.tenant_id))
            if source is None or source.kind != "video_final":
                raise NotFoundError("最终成片产物不存在", code="workflow_artifact_not_found")
            run = session.scalar(select(WorkflowRunModel).where(WorkflowRunModel.id == source.run_id))
            project = session.scalar(select(WorkspaceProjectModel).where(WorkspaceProjectModel.id == run.project_id)) if run else None
            if run is None or project is None or (principal.role == "creator" and project.created_by != principal.user_id):
                raise NotFoundError("最终成片产物不存在", code="workflow_artifact_not_found")
            if not can_manage_project(principal.role, principal.user_id, project.created_by):
                raise AuthorizationError("当前角色不能导出成片变体", code="workflow_export_forbidden")
            if run.status != "succeeded":
                raise ConflictError("只有成功完成的运行可导出", code="workflow_not_succeeded")
            source_path = storage.resolve(source.object_key)
            refs = (source.run_id, source.revision_id, source.task_id, source.attempt_id, source.sha256)
        results = []
        for variant in clean:
            temp_dir = Path(tempfile.mkdtemp(prefix="workflow-variant-"))
            try:
                output = temp_dir / "variant.mp4"
                w, h, fps = variant["width"], variant["height"], variant["fps"]
                vf = f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=0x071426,setsar=1,fps={fps},format=yuv420p"
                completed = subprocess.run(
                    [settings.ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y", "-i", str(source_path),
                     "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p",
                     "-r", str(fps), "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(output)],
                    capture_output=True, text=True, timeout=180, check=False,
                )
                if completed.returncode != 0 or not output.is_file() or output.stat().st_size <= 0:
                    raise RuntimeError("ffmpeg_variant_failed: " + (completed.stderr or "")[-800:])
                digest = hashlib.sha256(output.read_bytes()).hexdigest()
                size = output.stat().st_size
                row_id = new_id()
                object_key = f"tenants/{principal.tenant_id}/workflow/{refs[0]}/variants/{row_id}.mp4"
                storage.commit_temp(output, object_key)
                metadata = {"source_artifact_id": artifact_id, "source_sha256": refs[4], "derived": True,
                            "variant": variant, "width": w, "height": h, "fps": fps, "external_network": False}
                now = ensure_utc(utcnow())
                with tenant_session(principal.tenant_id, principal.user_id) as session:
                    row = WorkflowArtifactModel(id=row_id, tenant_id=principal.tenant_id, run_id=refs[0],
                        revision_id=refs[1], task_id=refs[2], attempt_id=refs[3],
                        kind=f"variant_{variant['label']}", name=f"{variant['label']}_{w}x{h}.mp4",
                        mime_type="video/mp4", object_key=object_key, size_bytes=size, sha256=digest,
                        metadata_json=metadata, created_at=now)
                    session.add(row)
                    session.flush()
                    results.append({"id": row.id, "kind": row.kind, "name": row.name, "mime_type": "video/mp4",
                                    "object_key": object_key, "size_bytes": size, "sha256": digest,
                                    "metadata_json": metadata, "created_at": _iso(now)})
            finally:
                shutil.rmtree(temp_dir, ignore_errors=True)
        return {"source_artifact_id": artifact_id, "variants": results}


export_service = ExportService()
