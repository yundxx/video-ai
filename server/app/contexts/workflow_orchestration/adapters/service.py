from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.contexts.rights_governance.adapters.models import AuthorizationGrantModel
from app.contexts.rights_governance.domain.authorization import effective_grant_status
from app.contexts.workspace_assets.adapters.persistence.workspace_models import (
    WorkspaceAssetModel, WorkspaceAssetVersionModel, WorkspaceProjectModel, WorkspaceVideoModel, VideoSourceModel,
)
from app.contexts.workspace_assets.domain.workspace import can_manage_project, can_restore
from app.contexts.workflow_orchestration.adapters.persistence.models import (
    PublishPackageModel, PublishPlanModel, PublishReceiptModel, ReviewDecisionModel, StageAttemptModel,
    StageTaskModel, WorkflowArtifactModel, WorkflowDefinitionModel, WorkflowRevisionModel, WorkflowRunModel,
    ZeroCostAuthorizationModel,
)
from app.contexts.workflow_orchestration.domain.workflow import (
    STAGE_NAMES, canonical_definition, default_definition, definition_checksum, validate_definition,
)
from app.platform.messaging.outbox import append_outbox
from app.platform.persistence.context import tenant_session
from app.shared_kernel.clock import ensure_utc, utcnow
from app.shared_kernel.errors import AuthorizationError, ConflictError, NotFoundError, ValidationError
from app.shared_kernel.events import new_event
from app.shared_kernel.ids import new_id
from app.shared_kernel.principal import AuthContext

REQUIRED_SCOPES = frozenset({"internal_review", "commercial_use", "edit", "publish"})
PROJECT_STATUSES = {"queued", "running", "waiting_review", "succeeded", "failed", "cancelled", "blocked"}


def _iso(value: Optional[datetime]) -> Optional[str]:
    return None if value is None else ensure_utc(value).isoformat()


def _principal(tenant_id: str, user_id: str, role: str) -> AuthContext:
    return AuthContext(user_id=user_id, tenant_id=tenant_id, role=role)


class WorkflowService:
    def __init__(self, clock=utcnow):
        self._clock = clock

    def _now(self) -> datetime:
        return ensure_utc(self._clock())

    def _admin(self, principal: AuthContext) -> None:
        if principal.role not in {"owner", "admin"}:
            raise AuthorizationError("仅 Owner/Admin 可管理流程定义", code="workflow_definition_forbidden")

    def _load_project_video(self, session: Session, principal: AuthContext, project_id: str, video_id: str):
        project = session.scalar(select(WorkspaceProjectModel).where(
            WorkspaceProjectModel.id == project_id, WorkspaceProjectModel.tenant_id == principal.tenant_id))
        if project is None or (principal.role == "creator" and project.created_by != principal.user_id):
            raise NotFoundError("项目不存在", code="project_not_found")
        video = session.scalar(select(WorkspaceVideoModel).where(
            WorkspaceVideoModel.id == video_id, WorkspaceVideoModel.project_id == project.id,
            WorkspaceVideoModel.tenant_id == principal.tenant_id))
        if video is None:
            raise NotFoundError("视频不存在", code="video_not_found")
        return project, video

    def _manage_video(self, principal: AuthContext, project: WorkspaceProjectModel) -> None:
        if not can_manage_project(principal.role, principal.user_id, project.created_by):
            raise AuthorizationError("当前角色不能管理该视频工作流", code="workflow_write_forbidden")

    def _definition_dict(self, row: WorkflowDefinitionModel) -> Dict[str, Any]:
        return {
            "id": row.id, "name": row.name, "version": row.version, "status": row.status,
            "definition": row.definition, "checksum": row.checksum, "created_by": row.created_by,
            "created_at": _iso(row.created_at), "updated_at": _iso(row.updated_at),
            "published_at": _iso(row.published_at), "published_by": row.published_by,
        }

    def list_definitions(self, principal: AuthContext) -> List[Dict[str, Any]]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            self._ensure_default(session, principal)
            rows = session.scalars(select(WorkflowDefinitionModel).where(
                WorkflowDefinitionModel.tenant_id == principal.tenant_id).order_by(
                WorkflowDefinitionModel.name, WorkflowDefinitionModel.version.desc()))
            return [self._definition_dict(row) for row in rows]

    def get_definition(self, principal: AuthContext, definition_id: str) -> Dict[str, Any]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            self._ensure_default(session, principal)
            row = session.scalar(select(WorkflowDefinitionModel).where(
                WorkflowDefinitionModel.id == definition_id, WorkflowDefinitionModel.tenant_id == principal.tenant_id))
            if row is None:
                raise NotFoundError("流程定义不存在", code="workflow_definition_not_found")
            return self._definition_dict(row)

    def _ensure_default(self, session: Session, principal: AuthContext) -> WorkflowDefinitionModel:
        row = session.scalar(select(WorkflowDefinitionModel).where(
            WorkflowDefinitionModel.tenant_id == principal.tenant_id,
            WorkflowDefinitionModel.name == "default-n01-n19",
            WorkflowDefinitionModel.status == "published").order_by(WorkflowDefinitionModel.version.desc()))
        if row is not None:
            return row
        now = self._now()
        definition = default_definition()
        row = WorkflowDefinitionModel(
            id=new_id(), tenant_id=principal.tenant_id, name="default-n01-n19", version=1,
            status="published", definition=definition, checksum=definition_checksum(definition),
            created_by=principal.user_id, published_by=principal.user_id, created_at=now,
            updated_at=now, published_at=now,
        )
        session.add(row)
        session.flush()
        return row

    def create_definition(self, principal: AuthContext, name: str, definition: Dict[str, Any], publish: bool = False) -> Dict[str, Any]:
        self._admin(principal)
        clean = name.strip()
        if not clean or len(clean) > 120:
            raise ValidationError("流程定义名称无效", code="workflow_name_invalid")
        try:
            validate_definition(definition, require_published=publish)
        except (ValueError, TypeError) as exc:
            raise ValidationError(str(exc), code=str(exc)) from exc
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            latest = session.scalar(select(func.max(WorkflowDefinitionModel.version)).where(
                WorkflowDefinitionModel.tenant_id == principal.tenant_id, WorkflowDefinitionModel.name == clean))
            row = WorkflowDefinitionModel(
                id=new_id(), tenant_id=principal.tenant_id, name=clean, version=int(latest or 0) + 1,
                status="published" if publish else "draft", definition=definition,
                checksum=definition_checksum(definition), created_by=principal.user_id,
                published_by=principal.user_id if publish else None, created_at=now, updated_at=now,
                published_at=now if publish else None,
            )
            session.add(row)
            session.flush()
            append_outbox(session, new_event("WorkflowDefinitionCreated", "WorkflowDefinition", row.id, row.version,
                                             principal.tenant_id, {"status": row.status, "checksum": row.checksum}))
            return self._definition_dict(row)

    def publish_definition(self, principal: AuthContext, definition_id: str) -> Dict[str, Any]:
        self._admin(principal)
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            row = session.scalar(select(WorkflowDefinitionModel).where(
                WorkflowDefinitionModel.id == definition_id, WorkflowDefinitionModel.tenant_id == principal.tenant_id).with_for_update())
            if row is None:
                raise NotFoundError("流程定义不存在", code="workflow_definition_not_found")
            if row.status == "published":
                return self._definition_dict(row)
            if row.status == "archived":
                raise ConflictError("已归档定义不可发布", code="workflow_definition_archived")
            try:
                validate_definition(row.definition, require_published=True)
            except (ValueError, TypeError) as exc:
                raise ValidationError(str(exc), code=str(exc)) from exc
            now = self._now()
            row.status = "published"
            row.published_at = now
            row.published_by = principal.user_id
            row.updated_at = now
            row.checksum = definition_checksum(row.definition)
            session.flush()
            return self._definition_dict(row)

    def update_definition(self, principal: AuthContext, definition_id: str, definition: Dict[str, Any], name: Optional[str] = None) -> Dict[str, Any]:
        self._admin(principal)
        try:
            validate_definition(definition, require_published=False)
        except (ValueError, TypeError) as exc:
            raise ValidationError(str(exc), code=str(exc)) from exc
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            row = session.scalar(select(WorkflowDefinitionModel).where(
                WorkflowDefinitionModel.id == definition_id,
                WorkflowDefinitionModel.tenant_id == principal.tenant_id).with_for_update())
            if row is None:
                raise NotFoundError("流程定义不存在", code="workflow_definition_not_found")
            if row.status != "draft":
                raise ConflictError("只有草稿定义可修改；已发布版本不可变，请创建新版本", code="workflow_definition_immutable")
            if name is not None:
                clean = name.strip()
                if not clean or len(clean) > 120:
                    raise ValidationError("流程定义名称无效", code="workflow_name_invalid")
                duplicate = session.scalar(select(func.count()).select_from(WorkflowDefinitionModel).where(
                    WorkflowDefinitionModel.tenant_id == principal.tenant_id,
                    WorkflowDefinitionModel.name == clean,
                    WorkflowDefinitionModel.version == row.version,
                    WorkflowDefinitionModel.id != row.id))
                if duplicate:
                    raise ConflictError("同名同版本定义已存在", code="workflow_definition_duplicate")
                row.name = clean
            row.definition = definition
            row.checksum = definition_checksum(definition)
            row.updated_at = self._now()
            session.flush()
            return self._definition_dict(row)

    def _run_dict(self, row: WorkflowRunModel) -> Dict[str, Any]:
        return {
            "id": row.id, "project_id": row.project_id, "video_id": row.video_id,
            "definition_id": row.definition_id, "definition_version": row.definition_version,
            "title": row.title, "input_json": row.input_json, "status": row.status,
            "current_revision": row.current_revision, "error_message": row.error_message,
            "created_by": row.created_by, "created_at": _iso(row.created_at), "updated_at": _iso(row.updated_at),
            "started_at": _iso(row.started_at), "completed_at": _iso(row.completed_at), "version": row.version,
        }

    def _task_dict(self, row: StageTaskModel) -> Dict[str, Any]:
        return {
            "id": row.id, "run_id": row.run_id, "revision_id": row.revision_id, "node_key": row.node_key,
            "stage_code": row.stage_code, "stage_name": row.stage_name, "status": row.status,
            "attempt": row.attempt, "max_attempts": row.max_attempts, "input_revision": row.input_revision,
            "input_json": row.input_json, "output_json": row.output_json, "available_at": _iso(row.available_at),
            "lease_owner": row.lease_owner, "lease_token": row.lease_token, "lease_expires_at": _iso(row.lease_expires_at),
            "heartbeat_at": _iso(row.heartbeat_at), "started_at": _iso(row.started_at), "completed_at": _iso(row.completed_at),
            "error_code": row.error_code, "error_message": row.error_message,
            "created_at": _iso(row.created_at), "updated_at": _iso(row.updated_at),
        }

    def _revision_dict(self, row: WorkflowRevisionModel) -> Dict[str, Any]:
        return {"id": row.id, "run_id": row.run_id, "revision_number": row.revision_number,
                "parent_revision_id": row.parent_revision_id, "trigger_type": row.trigger_type,
                "trigger_reason": row.trigger_reason, "input_json": row.input_json,
                "created_by": row.created_by, "created_at": _iso(row.created_at)}

    def _artifact_dict(self, row: WorkflowArtifactModel) -> Dict[str, Any]:
        return {"id": row.id, "run_id": row.run_id, "revision_id": row.revision_id, "task_id": row.task_id,
                "attempt_id": row.attempt_id, "kind": row.kind, "name": row.name, "mime_type": row.mime_type,
                "object_key": row.object_key, "size_bytes": row.size_bytes, "sha256": row.sha256,
                "metadata_json": row.metadata_json, "created_at": _iso(row.created_at)}

    def _new_revision(self, session: Session, run: WorkflowRunModel, parent: Optional[WorkflowRevisionModel],
                      number: int, trigger_type: str, reason: str, input_json: Dict[str, Any], user_id: Optional[str]) -> WorkflowRevisionModel:
        revision = WorkflowRevisionModel(
            id=new_id(), tenant_id=run.tenant_id, run_id=run.id, revision_number=number,
            parent_revision_id=parent.id if parent else None, trigger_type=trigger_type, trigger_reason=reason,
            input_json=input_json, created_by=user_id, created_at=self._now())
        session.add(revision)
        session.flush()
        definition = session.scalar(select(WorkflowDefinitionModel).where(WorkflowDefinitionModel.id == run.definition_id))
        assert definition is not None
        for node in definition.definition["nodes"]:
            code = node.get("stage_code") or "CUSTOM"
            task = StageTaskModel(
                id=new_id(), tenant_id=run.tenant_id, run_id=run.id, revision_id=revision.id,
                node_key=node["id"], stage_code=code, stage_name=node.get("stage_name") or STAGE_NAMES.get(code, node["id"]),
                status="pending", attempt=0, max_attempts=int(node.get("max_attempts", 3)), input_revision=number,
                input_json={"node": node, "run_input": input_json}, output_json={},
                idempotency_key=f"{run.id}:{number}:{node['id']}", available_at=self._now(),
                lease_token=0, created_at=self._now(), updated_at=self._now(),
            )
            session.add(task)
        session.flush()
        self.enqueue_ready(session, run, revision, definition)
        return revision

    def enqueue_ready(self, session: Session, run: WorkflowRunModel, revision: WorkflowRevisionModel,
                      definition: Optional[WorkflowDefinitionModel] = None) -> None:
        definition = definition or session.scalar(select(WorkflowDefinitionModel).where(WorkflowDefinitionModel.id == run.definition_id))
        if definition is None:
            return
        tasks = {t.node_key: t for t in session.scalars(select(StageTaskModel).where(
            StageTaskModel.run_id == run.id, StageTaskModel.revision_id == revision.id))}
        incoming: Dict[str, List[Dict[str, Any]]] = {key: [] for key in tasks}
        for edge in definition.definition.get("edges", []):
            if edge.get("target") in incoming and edge.get("source") in tasks:
                incoming[edge["target"]].append(edge)
        terminal = {"succeeded", "skipped", "failed", "cancelled", "blocked"}

        def edge_active(edge: Dict[str, Any], source: StageTaskModel) -> bool:
            condition = str(edge.get("condition", "always") or "always")
            if condition == "never":
                return False
            if condition == "on_failure":
                return source.status in {"failed", "blocked"}
            if condition in {"on_success", "always"} and source.status in {"failed", "blocked"}:
                return False
            if source.status not in {"succeeded", "skipped"}:
                return False
            if condition.startswith("equals:"):
                parts = condition.split(":", 2)
                if len(parts) != 3:
                    return False
                return source.status == "succeeded" and str((source.output_json or {}).get(parts[1])) == parts[2]
            return source.status == "succeeded" or (source.status == "skipped" and condition == "always_propagate")

        changed = True
        while changed:
            changed = False
            for key, task in tasks.items():
                if task.status != "pending":
                    continue
                edge_list = incoming[key]
                if not edge_list:
                    task.status = "queued"
                    task.available_at = self._now()
                    task.updated_at = self._now()
                    changed = True
                    continue
                preds = [tasks[edge["source"]] for edge in edge_list]
                if any(p.status not in terminal for p in preds):
                    continue
                if any(edge_active(edge, p) for edge, p in zip(edge_list, preds)):
                    task.status = "queued"
                    task.available_at = self._now()
                    task.updated_at = self._now()
                else:
                    task.status = "skipped"
                    task.output_json = {"skipped": True, "reason": "no_incoming_condition_matched"}
                    task.completed_at = self._now()
                    task.updated_at = self._now()
                changed = True
        session.flush()

    def create_run(self, principal: AuthContext, project_id: str, video_id: str, *, title: str,
                   input_json: Optional[Dict[str, Any]] = None, definition_id: Optional[str] = None) -> Dict[str, Any]:
        clean = title.strip()
        if not clean or len(clean) > 160:
            raise ValidationError("运行标题无效", code="workflow_run_title_invalid")
        payload = dict(input_json or {})
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            project, video = self._load_project_video(session, principal, project_id, video_id)
            self._manage_video(principal, project)
            if project.status != "active" or video.status != "active":
                raise ConflictError("归档项目或视频不能启动工作流", code="workflow_video_archived")
            if definition_id:
                definition = session.scalar(select(WorkflowDefinitionModel).where(
                    WorkflowDefinitionModel.id == definition_id, WorkflowDefinitionModel.tenant_id == principal.tenant_id))
                if definition is None or definition.status != "published":
                    raise ConflictError("工作流定义未发布或不存在", code="workflow_definition_not_published")
            else:
                definition = self._ensure_default(session, principal)
            run = WorkflowRunModel(
                id=new_id(), tenant_id=principal.tenant_id, project_id=project.id, video_id=video.id,
                definition_id=definition.id, definition_version=definition.version, title=clean,
                input_json=payload, status="queued", current_revision=1, created_by=principal.user_id,
                created_at=now, updated_at=now, version=1,
            )
            session.add(run)
            session.flush()
            self._new_revision(session, run, None, 1, "initial", "", payload, principal.user_id)
            append_outbox(session, new_event("WorkflowRunCreated", "WorkflowRun", run.id, 1,
                                             principal.tenant_id, {"definition_id": definition.id,
                                                                    "definition_version": definition.version}))
            return self._run_dict(run)

    def list_runs(self, principal: AuthContext, limit: int, offset: int, video_id: Optional[str] = None) -> Dict[str, Any]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            conditions = [WorkflowRunModel.tenant_id == principal.tenant_id]
            if video_id:
                conditions.append(WorkflowRunModel.video_id == video_id)
            if principal.role == "creator":
                conditions.append(WorkspaceProjectModel.created_by == principal.user_id)
            base = select(WorkflowRunModel).join(WorkspaceProjectModel, WorkspaceProjectModel.id == WorkflowRunModel.project_id).where(*conditions)
            total = session.scalar(select(func.count()).select_from(base.subquery())) or 0
            rows = list(session.scalars(base.order_by(WorkflowRunModel.created_at.desc(), WorkflowRunModel.id.desc()).limit(limit).offset(offset)))
            return {"items": [self._run_dict(r) for r in rows], "total": int(total), "limit": limit, "offset": offset}

    def _load_run(self, session: Session, principal: AuthContext, run_id: str) -> tuple[WorkflowRunModel, WorkspaceProjectModel]:
        run = session.scalar(select(WorkflowRunModel).where(WorkflowRunModel.id == run_id, WorkflowRunModel.tenant_id == principal.tenant_id))
        if run is None:
            raise NotFoundError("工作流运行不存在", code="workflow_run_not_found")
        project, _video = self._load_project_video(session, principal, run.project_id, run.video_id)
        return run, project

    def get_run(self, principal: AuthContext, run_id: str) -> Dict[str, Any]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            run, _project = self._load_run(session, principal, run_id)
            revision = session.scalar(select(WorkflowRevisionModel).where(WorkflowRevisionModel.run_id == run.id, WorkflowRevisionModel.revision_number == run.current_revision))
            tasks = list(session.scalars(select(StageTaskModel).where(StageTaskModel.run_id == run.id, StageTaskModel.revision_id == revision.id).order_by(StageTaskModel.created_at, StageTaskModel.node_key)))
            artifacts = list(session.scalars(select(WorkflowArtifactModel).where(WorkflowArtifactModel.run_id == run.id).order_by(WorkflowArtifactModel.created_at)))
            decisions = list(session.scalars(select(ReviewDecisionModel).where(ReviewDecisionModel.run_id == run.id).order_by(ReviewDecisionModel.created_at)))
            result = self._run_dict(run)
            result.update({
                "revision": self._revision_dict(revision) if revision else None,
                "tasks": [self._task_dict(t) for t in tasks],
                "artifacts": [self._artifact_dict(a) for a in artifacts],
                "reviews": [{"id": d.id, "task_id": d.task_id, "artifact_id": d.artifact_id, "revision_id": d.revision_id,
                             "decision": d.decision, "reason": d.reason, "decided_by": d.decided_by, "created_at": _iso(d.created_at)} for d in decisions],
            })
            return result

    def cancel_run(self, principal: AuthContext, run_id: str) -> Dict[str, Any]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            run, project = self._load_run(session, principal, run_id)
            self._manage_video(principal, project)
            if run.status == "cancelled":
                return self._run_dict(run)
            if run.status in {"succeeded", "failed"}:
                raise ConflictError("已终止的运行不能取消", code="workflow_run_terminal")
            now = self._now()
            run.status = "cancelled"
            run.completed_at = now
            run.updated_at = now
            run.version += 1
            for task in session.scalars(select(StageTaskModel).where(StageTaskModel.run_id == run.id, StageTaskModel.status.in_(["pending", "queued", "waiting_review", "running"]))):
                if task.status != "running":
                    task.status = "cancelled"
                    task.completed_at = now
                    task.updated_at = now
            session.flush()
            return self._run_dict(run)

    def list_pending_reviews(self, principal: AuthContext) -> List[Dict[str, Any]]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            conditions = [StageTaskModel.tenant_id == principal.tenant_id, StageTaskModel.status == "waiting_review"]
            if principal.role == "creator":
                conditions.append(WorkspaceProjectModel.created_by == principal.user_id)
            rows = session.execute(select(StageTaskModel, WorkflowRunModel).join(WorkflowRunModel, WorkflowRunModel.id == StageTaskModel.run_id).join(WorkspaceProjectModel, WorkspaceProjectModel.id == WorkflowRunModel.project_id).where(*conditions).order_by(StageTaskModel.updated_at)).all()
            return [{**self._task_dict(task), "run_title": run.title, "run_status": run.status, "current_revision": run.current_revision} for task, run in rows]

    def artifact_content(self, principal: AuthContext, artifact_id: str):
        from app.contexts.workspace_assets.adapters.object_storage import LocalObjectStorage
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            artifact = session.scalar(select(WorkflowArtifactModel).where(
                WorkflowArtifactModel.id == artifact_id, WorkflowArtifactModel.tenant_id == principal.tenant_id))
            if artifact is None:
                raise NotFoundError("产物不存在", code="workflow_artifact_not_found")
            run = session.scalar(select(WorkflowRunModel).where(WorkflowRunModel.id == artifact.run_id))
            if run is None or (principal.role == "creator" and run.created_by != principal.user_id):
                raise NotFoundError("产物不存在", code="workflow_artifact_not_found")
            return LocalObjectStorage().resolve(artifact.object_key), artifact.mime_type, artifact.name

    def review(self, principal: AuthContext, task_id: str, decision: str, reason: str = "", artifact_id: Optional[str] = None) -> Dict[str, Any]:
        if principal.role not in {"owner", "admin", "reviewer"}:
            raise AuthorizationError("仅 Owner/Admin/Reviewer 可审核", code="review_forbidden")
        if decision not in {"approved", "rejected"}:
            raise ValidationError("审核决定无效", code="review_decision_invalid")
        if decision == "rejected" and not reason.strip():
            raise ValidationError("退回必须填写原因", code="review_reason_required")
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            task = session.scalar(select(StageTaskModel).where(StageTaskModel.id == task_id, StageTaskModel.tenant_id == principal.tenant_id).with_for_update())
            if task is None:
                raise NotFoundError("审核任务不存在", code="review_task_not_found")
            run = session.scalar(select(WorkflowRunModel).where(WorkflowRunModel.id == task.run_id).with_for_update())
            revision = session.scalar(select(WorkflowRevisionModel).where(WorkflowRevisionModel.id == task.revision_id))
            if run is None or revision is None or run.current_revision != revision.revision_number:
                raise ConflictError("审核仅绑定当前 revision", code="review_revision_stale")
            if task.status != "waiting_review" or run.status != "waiting_review":
                raise ConflictError("任务不在等待审核状态", code="review_not_waiting")
            if artifact_id:
                artifact = session.scalar(select(WorkflowArtifactModel).where(WorkflowArtifactModel.id == artifact_id, WorkflowArtifactModel.run_id == run.id, WorkflowArtifactModel.revision_id == revision.id))
            else:
                artifact = session.scalar(select(WorkflowArtifactModel).where(WorkflowArtifactModel.run_id == run.id, WorkflowArtifactModel.revision_id == revision.id).order_by(WorkflowArtifactModel.created_at.desc()))
                artifact_id = artifact.id if artifact else None
            now = self._now()
            row = ReviewDecisionModel(id=new_id(), tenant_id=principal.tenant_id, run_id=run.id, task_id=task.id,
                                      artifact_id=artifact_id, revision_id=revision.id, decision=decision,
                                      reason=reason.strip(), decided_by=principal.user_id, created_at=now)
            session.add(row)
            session.flush()
            if decision == "approved":
                task.status = "succeeded"
                task.output_json = {**task.output_json, "review": {"decision": "approved", "by": principal.user_id, "at": _iso(now)}}
                task.completed_at = now
                task.updated_at = now
                run.status = "running"
                run.updated_at = now
                definition = session.scalar(select(WorkflowDefinitionModel).where(WorkflowDefinitionModel.id == run.definition_id))
                self.enqueue_ready(session, run, revision, definition)
            else:
                task.status = "failed"
                task.error_code = "review_rejected"
                task.error_message = reason.strip()
                task.completed_at = now
                task.updated_at = now
                new_number = run.current_revision + 1
                new_input = {**revision.input_json, "previous_review_rejection": {"task_id": task.id, "reason": reason.strip()}}
                run.current_revision = new_number
                run.status = "queued"
                run.error_message = None
                run.updated_at = now
                run.version += 1
                self._new_revision(session, run, revision, new_number, "review_rejected", reason.strip(), new_input, principal.user_id)
            session.flush()
            append_outbox(session, new_event("ReviewDecided", "StageTask", task.id, run.version, principal.tenant_id,
                                             {"decision": decision, "revision": revision.revision_number}))
            return {"id": row.id, "task_id": task.id, "artifact_id": row.artifact_id, "revision_id": row.revision_id,
                    "decision": decision, "reason": row.reason, "decided_by": row.decided_by, "created_at": _iso(row.created_at)}


workflow_service = WorkflowService()
