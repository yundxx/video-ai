from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy import func, select

from app.contexts.workspace_assets.adapters.persistence.workspace_models import WorkspaceProjectModel
from app.contexts.workspace_assets.domain.workspace import can_manage_project
from app.contexts.workflow_orchestration.adapters.persistence.models import (
    PublishPackageModel, PublishPlanModel, PublishReceiptModel, WorkflowArtifactModel, WorkflowRunModel,
)
from app.contexts.workflow_orchestration.adapters.service import WorkflowService, workflow_service, _iso
from app.platform.messaging.outbox import append_outbox
from app.platform.persistence.context import tenant_session
from app.shared_kernel.clock import ensure_utc, utcnow
from app.shared_kernel.errors import AuthorizationError, ConflictError, NotFoundError, ValidationError
from app.shared_kernel.events import new_event
from app.shared_kernel.ids import new_id
from app.shared_kernel.principal import AuthContext


class PublishService:
    def _now(self) -> datetime:
        return ensure_utc(utcnow())

    def _load(self, session, principal: AuthContext, plan_id: str, lock: bool = False):
        stmt = select(PublishPlanModel).where(PublishPlanModel.id == plan_id, PublishPlanModel.tenant_id == principal.tenant_id)
        if lock:
            stmt = stmt.with_for_update()
        plan = session.scalar(stmt)
        if plan is None:
            raise NotFoundError("发布计划不存在", code="publish_plan_not_found")
        run = session.scalar(select(WorkflowRunModel).where(WorkflowRunModel.id == plan.run_id))
        project = session.scalar(select(WorkspaceProjectModel).where(WorkspaceProjectModel.id == run.project_id)) if run else None
        if run is None or project is None or (principal.role == "creator" and project.created_by != principal.user_id):
            raise NotFoundError("发布计划不存在", code="publish_plan_not_found")
        return plan, run, project

    def _can_write(self, principal: AuthContext, project) -> None:
        if not can_manage_project(principal.role, principal.user_id, project.created_by):
            raise AuthorizationError("当前角色不能管理发布计划", code="publish_write_forbidden")

    def _plan_dict(self, row: PublishPlanModel, package: Optional[PublishPackageModel] = None) -> Dict[str, Any]:
        return {"id": row.id, "run_id": row.run_id, "video_id": row.video_id, "title": row.title,
                "description": row.description, "platform": row.platform, "scheduled_at": _iso(row.scheduled_at),
                "status": row.status, "created_by": row.created_by, "updated_by": row.updated_by,
                "created_at": _iso(row.created_at), "updated_at": _iso(row.updated_at), "version": row.version,
                "package_id": package.id if package else None, "package_sha256": package.package_sha256 if package else None}

    def _latest_package(self, session, plan_id: str):
        return session.scalar(select(PublishPackageModel).where(PublishPackageModel.plan_id == plan_id).order_by(PublishPackageModel.created_at.desc()))

    def list_plans(self, principal: AuthContext, limit: int, offset: int) -> Dict[str, Any]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            conditions = [PublishPlanModel.tenant_id == principal.tenant_id]
            if principal.role == "creator":
                conditions.append(WorkspaceProjectModel.created_by == principal.user_id)
            base = select(PublishPlanModel).join(WorkflowRunModel, WorkflowRunModel.id == PublishPlanModel.run_id).join(WorkspaceProjectModel, WorkspaceProjectModel.id == WorkflowRunModel.project_id).where(*conditions)
            total = session.scalar(select(func.count()).select_from(base.subquery())) or 0
            rows = list(session.scalars(base.order_by(PublishPlanModel.created_at.desc()).limit(limit).offset(offset)))
            return {"items": [self._plan_dict(row, self._latest_package(session, row.id)) for row in rows], "total": int(total), "limit": limit, "offset": offset}

    def get_plan(self, principal: AuthContext, plan_id: str) -> Dict[str, Any]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            plan, run, _project = self._load(session, principal, plan_id)
            package = self._latest_package(session, plan.id)
            receipts = list(session.scalars(select(PublishReceiptModel).where(PublishReceiptModel.plan_id == plan.id).order_by(PublishReceiptModel.created_at)))
            result = self._plan_dict(plan, package)
            result["run_status"] = run.status
            result["package"] = None if package is None else {"id": package.id, "run_id": package.run_id, "artifact_id": package.artifact_id,
                "title": package.title, "description": package.description, "platform": package.platform, "scheduled_at": _iso(package.scheduled_at),
                "manifest_json": package.manifest_json, "package_sha256": package.package_sha256, "created_by": package.created_by, "created_at": _iso(package.created_at)}
            result["receipts"] = [{"id": r.id, "package_id": r.package_id, "attempt_no": r.attempt_no, "outcome": r.outcome,
                "receipt_json": r.receipt_json, "created_by": r.created_by, "created_at": _iso(r.created_at)} for r in receipts]
            return result

    def create_plan(self, principal: AuthContext, *, run_id: str, title: str, description: str, platform: str, scheduled_at: Optional[str]) -> Dict[str, Any]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            run = session.scalar(select(WorkflowRunModel).where(WorkflowRunModel.id == run_id, WorkflowRunModel.tenant_id == principal.tenant_id))
            if run is None:
                raise NotFoundError("工作流运行不存在", code="workflow_run_not_found")
            project = session.scalar(select(WorkspaceProjectModel).where(WorkspaceProjectModel.id == run.project_id))
            if project is None or (principal.role == "creator" and project.created_by != principal.user_id):
                raise NotFoundError("工作流运行不存在", code="workflow_run_not_found")
            self._can_write(principal, project)
            if run.status != "succeeded":
                raise ConflictError("仅已成功完成并批准成片的工作流可创建发布计划", code="publish_run_not_approved")
            artifact = session.scalar(select(WorkflowArtifactModel).where(WorkflowArtifactModel.run_id == run.id, WorkflowArtifactModel.kind == "video_final").order_by(WorkflowArtifactModel.created_at.desc()))
            if artifact is None:
                raise ConflictError("工作流尚无真实成片产物", code="publish_final_artifact_missing")
            try:
                schedule = datetime.fromisoformat(scheduled_at.replace("Z", "+00:00")) if scheduled_at else None
                if schedule is not None:
                    schedule = ensure_utc(schedule)
            except ValueError as exc:
                raise ValidationError("排期时间格式无效", code="publish_schedule_invalid") from exc
            now = self._now()
            plan = PublishPlanModel(id=new_id(), tenant_id=principal.tenant_id, run_id=run.id, video_id=run.video_id,
                title=title.strip(), description=description, platform=platform, scheduled_at=schedule,
                status="scheduled" if schedule else "draft", created_by=principal.user_id, updated_by=principal.user_id,
                created_at=now, updated_at=now, version=1)
            if not plan.title or len(plan.title) > 160:
                raise ValidationError("发布标题无效", code="publish_title_invalid")
            session.add(plan)
            session.flush()
            append_outbox(session, new_event("PublishPlanCreated", "PublishPlan", plan.id, plan.version, principal.tenant_id, {"run_id": run.id}))
            return self._plan_dict(plan)

    def update_plan(self, principal: AuthContext, plan_id: str, changes: Dict[str, Any]) -> Dict[str, Any]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            plan, _run, project = self._load(session, principal, plan_id, lock=True)
            self._can_write(principal, project)
            if plan.status not in {"draft", "scheduled"}:
                raise ConflictError("已生成发布包的计划不可原地修改", code="publish_plan_locked")
            for key in ("title", "description", "platform"):
                if key in changes and changes[key] is not None:
                    value = str(changes[key]).strip() if key == "title" else str(changes[key])
                    if key == "title" and (not value or len(value) > 160):
                        raise ValidationError("发布标题无效", code="publish_title_invalid")
                    setattr(plan, key, value)
            if "scheduled_at" in changes:
                raw = changes["scheduled_at"]
                if raw is None or raw == "":
                    plan.scheduled_at = None
                else:
                    try:
                        plan.scheduled_at = ensure_utc(datetime.fromisoformat(str(raw).replace("Z", "+00:00")))
                    except ValueError as exc:
                        raise ValidationError("排期时间格式无效", code="publish_schedule_invalid") from exc
            plan.status = "scheduled" if plan.scheduled_at else "draft"
            plan.updated_by = principal.user_id
            plan.updated_at = self._now()
            plan.version += 1
            session.flush()
            return self._plan_dict(plan)

    def create_package(self, principal: AuthContext, plan_id: str) -> Dict[str, Any]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            plan, run, project = self._load(session, principal, plan_id, lock=True)
            self._can_write(principal, project)
            if plan.status not in {"draft", "scheduled"}:
                raise ConflictError("当前发布计划状态不可生成发布包", code="publish_plan_locked")
            artifact = session.scalar(select(WorkflowArtifactModel).where(WorkflowArtifactModel.run_id == run.id, WorkflowArtifactModel.kind == "video_final").order_by(WorkflowArtifactModel.created_at.desc()))
            if artifact is None:
                raise ConflictError("缺少成片产物", code="publish_final_artifact_missing")
            manifest = {"schema_version": 1, "dry_run": True, "external_network": False, "run_id": run.id,
                        "revision": run.current_revision, "artifact_id": artifact.id, "artifact_sha256": artifact.sha256,
                        "artifact_mime": artifact.mime_type, "artifact_size_bytes": artifact.size_bytes,
                        "title": plan.title, "description": plan.description, "platform": plan.platform,
                        "scheduled_at": _iso(plan.scheduled_at)}
            canonical = json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
            digest = hashlib.sha256(canonical).hexdigest()
            now = self._now()
            package = PublishPackageModel(id=new_id(), tenant_id=principal.tenant_id, plan_id=plan.id, run_id=run.id,
                artifact_id=artifact.id, title=plan.title, description=plan.description, platform=plan.platform,
                scheduled_at=plan.scheduled_at, manifest_json=manifest, package_sha256=digest,
                created_by=principal.user_id, created_at=now)
            session.add(package)
            plan.status = "ready"
            plan.updated_by = principal.user_id
            plan.updated_at = now
            plan.version += 1
            session.flush()
            append_outbox(session, new_event("PublishPackageCreated", "PublishPlan", plan.id, plan.version, principal.tenant_id, {"package_id": package.id, "sha256": digest}))
            return {"id": package.id, "plan_id": plan.id, "package_sha256": digest, "manifest_json": manifest, "created_at": _iso(now)}

    def confirm(self, principal: AuthContext, plan_id: str, simulate: str = "succeeded") -> Dict[str, Any]:
        if simulate not in {"succeeded", "failed", "unknown"}:
            raise ValidationError("Dry-run 模拟结果无效", code="publish_simulate_invalid")
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            plan, _run, project = self._load(session, principal, plan_id, lock=True)
            self._can_write(principal, project)
            if plan.status != "ready":
                raise ConflictError("只有已生成发布包且待确认的计划可执行 Dry-run", code="publish_not_ready")
            package = self._latest_package(session, plan.id)
            if package is None:
                raise ConflictError("发布包不存在", code="publish_package_missing")
            artifact = session.scalar(select(WorkflowArtifactModel).where(WorkflowArtifactModel.id == package.artifact_id))
            now = self._now()
            token = hashlib.sha256(f"{package.id}:{package.package_sha256}:{simulate}".encode()).hexdigest()[:24]
            receipt = {"mode": "deterministic_dry_run", "external_network": False, "browser_launched": False,
                       "public_publish": False, "adapter": "local_deterministic_dry_run_v1", "platform": package.platform,
                       "package_sha256": package.package_sha256, "artifact_sha256": artifact.sha256 if artifact else None,
                       "token": token, "simulated": True, "simulation": simulate}
            row = PublishReceiptModel(id=new_id(), tenant_id=principal.tenant_id, plan_id=plan.id, package_id=package.id,
                attempt_no=1, outcome=simulate, receipt_json=receipt, created_by=principal.user_id, created_at=now)
            session.add(row)
            plan.status = simulate
            plan.updated_by = principal.user_id
            plan.updated_at = now
            plan.version += 1
            session.flush()
            append_outbox(session, new_event("PublishDryRunCompleted", "PublishPlan", plan.id, plan.version, principal.tenant_id, {"outcome": simulate, "token": token}))
            return {"id": row.id, "plan_id": plan.id, "package_id": package.id, "attempt_no": 1, "outcome": simulate,
                    "receipt_json": receipt, "created_at": _iso(now), "plan_status": plan.status}


publish_service = PublishService()
