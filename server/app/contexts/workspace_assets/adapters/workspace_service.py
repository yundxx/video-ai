from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import datetime, timedelta
from pathlib import PurePosixPath
from typing import Any, Dict, List, Optional, Protocol, Tuple

from sqlalchemy import func, or_, select
from sqlalchemy import update as sa_update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.contexts.ai_capability_cost.adapters.models import (
    VideoBudgetModel,
)
from app.contexts.ai_capability_cost.adapters.sqlalchemy_service import budget_service
from app.contexts.rights_governance.adapters.models import AuthorizationGrantModel
from app.contexts.rights_governance.domain.authorization import effective_grant_status
from app.contexts.workspace_assets.adapters.object_storage import LocalObjectStorage
from app.contexts.workspace_assets.adapters.persistence.models import (
    MembershipModel,
    RefreshTokenModel,
    UserModel,
)
from app.contexts.workspace_assets.adapters.persistence.workspace_models import (
    WorkspaceAssetModel,
    WorkspaceAssetVersionModel,
    WorkspaceProjectModel,
    WorkspaceVideoModel,
    VideoSourceModel,
)
from app.contexts.workspace_assets.domain.workspace import (
    VIDEO_SOURCE_ROLES,
    can_assign_owner,
    can_create_project,
    can_manage_asset,
    can_manage_members,
    can_manage_project,
    can_restore,
    classify_upload_filename,
    validate_aspect_ratio,
    validate_source_role_kind,
    validate_upload_size,
)
from app.platform.messaging.outbox import append_outbox
from app.platform.persistence.context import tenant_session
from app.shared_kernel.clock import ensure_utc, utcnow
from app.shared_kernel.errors import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from app.shared_kernel.events import new_event
from app.shared_kernel.ids import new_id
from app.shared_kernel.principal import ADMIN_ROLES, ROLES, AuthContext


class AsyncUpload(Protocol):
    filename: Optional[str]

    async def read(self, size: int = -1) -> bytes: ...
    async def close(self) -> None: ...


def _iso(value: Optional[datetime]) -> Optional[str]:
    return None if value is None else ensure_utc(value).isoformat()


class WorkspaceService:
    def __init__(self, clock=utcnow, storage: Optional[LocalObjectStorage] = None) -> None:
        self._clock = clock
        self.storage = storage or LocalObjectStorage()

    def _now(self) -> datetime:
        return ensure_utc(self._clock())

    # ---- policies / loaders -------------------------------------------------
    def _load_project(self, session: Session, principal: AuthContext, project_id: str) -> WorkspaceProjectModel:
        project = session.scalar(
            select(WorkspaceProjectModel).where(
                WorkspaceProjectModel.id == project_id,
                WorkspaceProjectModel.tenant_id == principal.tenant_id,
            )
        )
        if project is None:
            raise NotFoundError("项目不存在", code="project_not_found")
        if principal.role == "creator" and project.created_by != principal.user_id:
            raise NotFoundError("项目不存在", code="project_not_found")
        return project

    def _load_project_for_write(
        self, session: Session, principal: AuthContext, project_id: str, *, lock: bool = False
    ) -> WorkspaceProjectModel:
        stmt = select(WorkspaceProjectModel).where(
            WorkspaceProjectModel.id == project_id,
            WorkspaceProjectModel.tenant_id == principal.tenant_id,
        )
        if lock:
            stmt = stmt.with_for_update()
        project = session.scalar(stmt)
        if project is None:
            raise NotFoundError("项目不存在", code="project_not_found")
        if principal.role == "creator" and project.created_by != principal.user_id:
            raise NotFoundError("项目不存在", code="project_not_found")
        if not can_manage_project(principal.role, principal.user_id, project.created_by):
            raise AuthorizationError("当前角色不能管理该项目", code="project_write_forbidden")
        return project

    @staticmethod
    def _project_dict(project: WorkspaceProjectModel) -> Dict[str, Any]:
        return {
            "id": project.id,
            "name": project.name,
            "description": project.description,
            "status": project.status,
            "created_by": project.created_by,
            "updated_by": project.updated_by,
            "archived_by": project.archived_by,
            "archived_at": _iso(project.archived_at),
            "created_at": _iso(project.created_at),
            "updated_at": _iso(project.updated_at),
            "version": project.version,
        }

    def _budget_summary(self, session: Session, video_id: str) -> Optional[Dict[str, Any]]:
        budget = session.scalar(select(VideoBudgetModel).where(VideoBudgetModel.video_id == video_id))
        if budget is None:
            return None
        remaining = budget.limit_fen - budget.spent_fen - budget.reserved_fen - budget.uncertain_fen
        return {
            "budget_id": budget.id,
            "limit_fen": budget.limit_fen,
            "spent_fen": budget.spent_fen,
            "reserved_fen": budget.reserved_fen,
            "uncertain_fen": budget.uncertain_fen,
            "overage_fen": budget.overage_fen,
            "remaining_fen": remaining,
            "budget_status": budget.status,
            "billing_exception": budget.billing_exception,
            "hard_cap_fen": 1000,
        }

    def _video_dict(self, session: Session, video: WorkspaceVideoModel) -> Dict[str, Any]:
        budget = self._budget_summary(session, video.id)
        assert budget is not None
        return {
            "id": video.id,
            "project_id": video.project_id,
            "title": video.title,
            "description": video.description,
            "target_duration_seconds": video.target_duration_seconds,
            "aspect_ratio": video.aspect_ratio,
            "status": video.status,
            "created_by": video.created_by,
            "archived_by": video.archived_by,
            "archived_at": _iso(video.archived_at),
            "created_at": _iso(video.created_at),
            "updated_at": _iso(video.updated_at),
            "version": video.version,
            **budget,
        }

    def _load_video(
        self, session: Session, principal: AuthContext, video_id: str, *, lock: bool = False
    ) -> WorkspaceVideoModel:
        stmt = select(WorkspaceVideoModel).where(
            WorkspaceVideoModel.id == video_id,
            WorkspaceVideoModel.tenant_id == principal.tenant_id,
        )
        if lock:
            stmt = stmt.with_for_update()
        video = session.scalar(stmt)
        if video is None:
            raise NotFoundError("视频不存在", code="video_not_found")
        project = session.scalar(
            select(WorkspaceProjectModel).where(WorkspaceProjectModel.id == video.project_id)
        )
        if project is None or (principal.role == "creator" and project.created_by != principal.user_id):
            raise NotFoundError("视频不存在", code="video_not_found")
        return video

    def _load_asset(
        self, session: Session, principal: AuthContext, asset_id: str, *, lock: bool = False
    ) -> Tuple[WorkspaceAssetModel, WorkspaceProjectModel]:
        stmt = select(WorkspaceAssetModel).where(
            WorkspaceAssetModel.id == asset_id,
            WorkspaceAssetModel.tenant_id == principal.tenant_id,
        )
        if lock:
            stmt = stmt.with_for_update()
        asset = session.scalar(stmt)
        if asset is None:
            raise NotFoundError("素材不存在", code="asset_not_found")
        project = session.scalar(
            select(WorkspaceProjectModel).where(WorkspaceProjectModel.id == asset.project_id)
        )
        if project is None:
            raise NotFoundError("素材不存在", code="asset_not_found")
        if principal.role == "creator" and principal.user_id not in {
            project.created_by,
            asset.created_by,
        }:
            raise NotFoundError("素材不存在", code="asset_not_found")
        return asset, project

    def _grant_counts(
        self, session: Session, asset_id: str, version_id: Optional[str], now: datetime
    ) -> Tuple[int, int]:
        if version_id is None:
            return 0, 0
        grants = list(
            session.scalars(
                select(AuthorizationGrantModel).where(
                    AuthorizationGrantModel.asset_id == asset_id,
                    AuthorizationGrantModel.asset_version_id == version_id,
                )
            )
        )
        active = 0
        expiring = 0
        for grant in grants:
            status = effective_grant_status(
                revoked=grant.status == "revoked",
                valid_from=grant.valid_from,
                valid_until=grant.valid_until,
                now=now,
            )
            if status == "active":
                active += 1
                if grant.valid_until is not None and ensure_utc(grant.valid_until) <= now + timedelta(days=7):
                    expiring += 1
        return active, expiring

    def _load_asset_version(
        self, session: Session, asset: WorkspaceAssetModel, version_id: Optional[str]
    ) -> WorkspaceAssetVersionModel:
        target = version_id or asset.current_version_id
        version = session.scalar(
            select(WorkspaceAssetVersionModel).where(
                WorkspaceAssetVersionModel.id == target,
                WorkspaceAssetVersionModel.asset_id == asset.id,
                WorkspaceAssetVersionModel.tenant_id == asset.tenant_id,
            )
        )
        if version is None:
            raise NotFoundError("素材版本不存在", code="asset_version_not_found")
        return version

    def _version_dict(
        self, session: Session, asset: WorkspaceAssetModel, version: WorkspaceAssetVersionModel, now: datetime
    ) -> Dict[str, Any]:
        active, expiring = self._grant_counts(session, asset.id, version.id, now)
        return {
            "id": version.id,
            "asset_id": version.asset_id,
            "version_number": version.version_number,
            "name": version.name,
            "original_filename": version.original_filename,
            "media_type": version.media_type,
            "kind": version.kind,
            "size_bytes": version.size_bytes,
            "sha256": version.sha256,
            "object_key": version.object_key,
            "media_metadata": version.media_metadata,
            "created_by": version.created_by,
            "created_at": _iso(version.created_at),
            "is_current": asset.current_version_id == version.id,
            "active_authorization_count": active,
            "expiring_authorization_count": expiring,
            "authorization_state": "authorized" if active else "none",
        }

    def _asset_dict(
        self, session: Session, asset: WorkspaceAssetModel, now: Optional[datetime] = None
    ) -> Dict[str, Any]:
        now = now or self._now()
        active, expiring = self._grant_counts(session, asset.id, asset.current_version_id, now)
        current = None
        if asset.current_version_id is not None:
            current = session.scalar(
                select(WorkspaceAssetVersionModel).where(
                    WorkspaceAssetVersionModel.id == asset.current_version_id,
                    WorkspaceAssetVersionModel.asset_id == asset.id,
                )
            )
        return {
            "id": asset.id,
            "project_id": asset.project_id,
            "video_id": asset.video_id,
            "name": asset.name,
            "original_filename": asset.original_filename,
            "media_type": asset.media_type,
            "kind": asset.kind,
            "size_bytes": asset.size_bytes,
            "sha256": asset.sha256,
            "object_key": asset.object_key,
            "media_metadata": asset.media_metadata,
            "status": asset.status,
            "source": asset.source,
            "created_by": asset.created_by,
            "archived_by": asset.archived_by,
            "archived_at": _iso(asset.archived_at),
            "created_at": _iso(asset.created_at),
            "updated_at": _iso(asset.updated_at),
            "version": asset.version,
            "current_version_id": asset.current_version_id,
            "current_version_number": current.version_number if current is not None else 0,
            "active_authorization_count": active,
            "expiring_authorization_count": expiring,
            "authorization_state": "authorized" if active else "none",
        }

    @staticmethod
    def _member_dict(membership: MembershipModel, user: UserModel) -> Dict[str, Any]:
        return {
            "membership_id": membership.id,
            "user_id": user.id,
            "email": user.email,
            "display_name": user.display_name,
            "role": membership.role,
            "status": membership.status,
            "created_at": _iso(membership.created_at),
        }

    # ---- overview / projects / videos --------------------------------------
    def overview(self, principal: AuthContext) -> Dict[str, Any]:
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            project_cond = WorkspaceProjectModel.tenant_id == principal.tenant_id
            if principal.role == "creator":
                project_cond = project_cond & (WorkspaceProjectModel.created_by == principal.user_id)
            p_active = session.scalar(
                select(func.count()).select_from(WorkspaceProjectModel).where(
                    project_cond, WorkspaceProjectModel.status == "active"
                )
            ) or 0
            p_archived = session.scalar(
                select(func.count()).select_from(WorkspaceProjectModel).where(
                    project_cond, WorkspaceProjectModel.status == "archived"
                )
            ) or 0

            video_cond = WorkspaceVideoModel.tenant_id == principal.tenant_id
            asset_cond = WorkspaceAssetModel.tenant_id == principal.tenant_id
            grant_cond = AuthorizationGrantModel.tenant_id == principal.tenant_id
            if principal.role == "creator":
                video_cond = video_cond & (WorkspaceProjectModel.created_by == principal.user_id)
                asset_cond = asset_cond & (
                    (WorkspaceProjectModel.created_by == principal.user_id)
                    | (WorkspaceAssetModel.created_by == principal.user_id)
                )
                grant_cond = grant_cond & (
                    (WorkspaceProjectModel.created_by == principal.user_id)
                    | (WorkspaceAssetModel.created_by == principal.user_id)
                )
            v_rows = session.execute(
                select(WorkspaceVideoModel.status, func.count())
                .join(WorkspaceProjectModel, WorkspaceProjectModel.id == WorkspaceVideoModel.project_id)
                .where(video_cond)
                .group_by(WorkspaceVideoModel.status)
            ).all()
            a_rows = session.execute(
                select(WorkspaceAssetModel.status, func.count())
                .join(WorkspaceProjectModel, WorkspaceProjectModel.id == WorkspaceAssetModel.project_id)
                .where(asset_cond)
                .group_by(WorkspaceAssetModel.status)
            ).all()
            grants = session.execute(
                select(AuthorizationGrantModel.valid_from, AuthorizationGrantModel.valid_until, AuthorizationGrantModel.status)
                .join(WorkspaceAssetModel, WorkspaceAssetModel.id == AuthorizationGrantModel.asset_id)
                .join(WorkspaceProjectModel, WorkspaceProjectModel.id == WorkspaceAssetModel.project_id)
                .where(
                    grant_cond,
                    AuthorizationGrantModel.asset_version_id == WorkspaceAssetModel.current_version_id,
                )
            ).all()
            active_grants = sum(
                1
                for valid_from, valid_until, status in grants
                if effective_grant_status(
                    revoked=status == "revoked",
                    valid_from=valid_from,
                    valid_until=valid_until,
                    now=now,
                ) == "active"
            )
            v_map = {str(status): int(count) for status, count in v_rows}
            a_map = {str(status): int(count) for status, count in a_rows}
            return {
                "projects": {"active": int(p_active), "archived": int(p_archived)},
                "videos": {"active": v_map.get("active", 0), "archived": v_map.get("archived", 0)},
                "assets": {"active": a_map.get("active", 0), "archived": a_map.get("archived", 0)},
                "active_authorizations": active_grants,
            }

    def list_projects(
        self, principal: AuthContext, limit: int, offset: int, search: str = "", status: str = "active"
    ) -> Dict[str, Any]:
        if status not in {"active", "archived", "all"}:
            raise ValidationError("项目状态筛选无效")
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            conditions = [WorkspaceProjectModel.tenant_id == principal.tenant_id]
            if principal.role == "creator":
                conditions.append(WorkspaceProjectModel.created_by == principal.user_id)
            if status != "all":
                conditions.append(WorkspaceProjectModel.status == status)
            term = search.strip()
            if term:
                like = f"%{term}%"
                conditions.append(
                    or_(WorkspaceProjectModel.name.ilike(like), WorkspaceProjectModel.description.ilike(like))
                )
            total = session.scalar(select(func.count()).select_from(WorkspaceProjectModel).where(*conditions)) or 0
            rows = list(
                session.scalars(
                    select(WorkspaceProjectModel)
                    .where(*conditions)
                    .order_by(WorkspaceProjectModel.created_at.desc(), WorkspaceProjectModel.id.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )
            return {"items": [self._project_dict(p) for p in rows], "total": int(total), "limit": limit, "offset": offset}

    def create_project(self, principal: AuthContext, name: str, description: str = "") -> Dict[str, Any]:
        if not can_create_project(principal.role):
            raise AuthorizationError("当前角色不能创建项目", code="project_create_forbidden")
        clean = name.strip()
        if not clean or len(clean) > 160:
            raise ValidationError("项目名称长度必须在 1..160 之间")
        if len(description) > 5000:
            raise ValidationError("项目说明过长")
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            project = WorkspaceProjectModel(
                id=new_id(), tenant_id=principal.tenant_id, name=clean, description=description,
                status="active", created_by=principal.user_id, updated_by=principal.user_id,
                created_at=now, updated_at=now, version=1,
            )
            session.add(project)
            session.flush()
            append_outbox(
                session,
                new_event("ProjectCreated", "WorkspaceProject", project.id, project.version, principal.tenant_id,
                          {"name": project.name, "created_by": principal.user_id}),
            )
            return self._project_dict(project)

    def get_project(self, principal: AuthContext, project_id: str) -> Dict[str, Any]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            return self._project_dict(self._load_project(session, principal, project_id))

    def update_project(self, principal: AuthContext, project_id: str, changes: Dict[str, Any]) -> Dict[str, Any]:
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            project = self._load_project_for_write(session, principal, project_id, lock=True)
            if project.status == "archived":
                raise ConflictError("项目已归档，请先恢复再编辑", code="project_archived")
            if "name" in changes:
                name = str(changes["name"]).strip()
                if not name or len(name) > 160:
                    raise ValidationError("项目名称长度必须在 1..160 之间")
                project.name = name
            if "description" in changes:
                desc = str(changes["description"])
                if len(desc) > 5000:
                    raise ValidationError("项目说明过长")
                project.description = desc
            project.updated_by = principal.user_id
            project.updated_at = now
            project.version += 1
            session.flush()
            return self._project_dict(project)

    def archive_project(self, principal: AuthContext, project_id: str) -> Dict[str, Any]:
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            project = self._load_project_for_write(session, principal, project_id, lock=True)
            if project.status == "archived":
                return self._project_dict(project)
            project.status = "archived"
            project.archived_at = now
            project.archived_by = principal.user_id
            project.updated_at = now
            project.updated_by = principal.user_id
            project.version += 1
            session.flush()
            append_outbox(
                session,
                new_event("ProjectArchived", "WorkspaceProject", project.id, project.version, principal.tenant_id,
                          {"budget_reset": False}),
            )
            return self._project_dict(project)

    def restore_project(self, principal: AuthContext, project_id: str) -> Dict[str, Any]:
        if not can_restore(principal.role):
            raise AuthorizationError("仅 Owner/Admin 可恢复归档项目", code="restore_forbidden")
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            project = self._load_project(session, principal, project_id)
            if project.status == "active":
                return self._project_dict(project)
            project.status = "active"
            project.archived_at = None
            project.archived_by = None
            project.updated_at = now
            project.updated_by = principal.user_id
            project.version += 1
            session.flush()
            return self._project_dict(project)

    def create_video(
        self,
        principal: AuthContext,
        project_id: str,
        *,
        title: str,
        description: str = "",
        target_duration_seconds: Optional[int] = None,
        aspect_ratio: str = "9:16",
    ) -> Dict[str, Any]:
        clean_title = title.strip()
        if not clean_title or len(clean_title) > 160:
            raise ValidationError("视频标题长度必须在 1..160 之间")
        if len(description) > 5000:
            raise ValidationError("视频说明过长")
        validate_aspect_ratio(aspect_ratio)
        if target_duration_seconds is not None and not (1 <= target_duration_seconds <= 3600):
            raise ValidationError("目标时长必须在 1..3600 秒之间")
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            project = self._load_project_for_write(session, principal, project_id, lock=True)
            if project.status != "active":
                raise ConflictError("归档项目不能新建视频", code="project_archived")
            video_id = new_id()
            video = WorkspaceVideoModel(
                id=video_id, tenant_id=principal.tenant_id, project_id=project.id,
                title=clean_title, description=description,
                target_duration_seconds=target_duration_seconds, aspect_ratio=aspect_ratio,
                status="active", created_by=principal.user_id,
                created_at=now, updated_at=now, version=1,
            )
            session.add(video)
            session.flush()
            # Same transaction: failure to create the budget rolls the video insert back.
            budget_service.create_budget_in_session(session, principal, video.id, now=now)
            session.flush()
            append_outbox(
                session,
                new_event("VideoCreated", "WorkspaceVideo", video.id, video.version, principal.tenant_id,
                          {"project_id": project.id, "budget_created": True}),
            )
            return self._video_dict(session, video)

    def list_videos(
        self, principal: AuthContext, project_id: str, limit: int, offset: int, status: str = "active"
    ) -> Dict[str, Any]:
        if status not in {"active", "archived", "all"}:
            raise ValidationError("视频状态筛选无效")
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            self._load_project(session, principal, project_id)
            conditions = [
                WorkspaceVideoModel.tenant_id == principal.tenant_id,
                WorkspaceVideoModel.project_id == project_id,
            ]
            if status != "all":
                conditions.append(WorkspaceVideoModel.status == status)
            total = session.scalar(select(func.count()).select_from(WorkspaceVideoModel).where(*conditions)) or 0
            rows = list(
                session.scalars(
                    select(WorkspaceVideoModel).where(*conditions)
                    .order_by(WorkspaceVideoModel.created_at.desc(), WorkspaceVideoModel.id.desc())
                    .limit(limit).offset(offset)
                )
            )
            return {
                "items": [self._video_dict(session, row) for row in rows],
                "total": int(total), "limit": limit, "offset": offset,
            }

    def get_video(self, principal: AuthContext, video_id: str) -> Dict[str, Any]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            return self._video_dict(session, self._load_video(session, principal, video_id))

    def update_video(self, principal: AuthContext, video_id: str, changes: Dict[str, Any]) -> Dict[str, Any]:
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            video = self._load_video(session, principal, video_id, lock=True)
            project = session.scalar(select(WorkspaceProjectModel).where(WorkspaceProjectModel.id == video.project_id))
            if project is None or not can_manage_project(principal.role, principal.user_id, project.created_by):
                raise AuthorizationError("当前角色不能修改该视频", code="video_write_forbidden")
            if video.status == "archived" or project.status == "archived":
                raise ConflictError("归档状态不能编辑，请先恢复", code="video_or_project_archived")
            if "title" in changes:
                title = str(changes["title"]).strip()
                if not title or len(title) > 160:
                    raise ValidationError("视频标题长度必须在 1..160 之间")
                video.title = title
            if "description" in changes:
                desc = str(changes["description"])
                if len(desc) > 5000:
                    raise ValidationError("视频说明过长")
                video.description = desc
            if "target_duration_seconds" in changes:
                value = changes["target_duration_seconds"]
                if value is not None and not (1 <= int(value) <= 3600):
                    raise ValidationError("目标时长必须在 1..3600 秒之间")
                video.target_duration_seconds = int(value) if value is not None else None
            if "aspect_ratio" in changes:
                video.aspect_ratio = validate_aspect_ratio(str(changes["aspect_ratio"]))
            video.updated_at = now
            video.version += 1
            session.flush()
            return self._video_dict(session, video)

    def archive_video(self, principal: AuthContext, video_id: str) -> Dict[str, Any]:
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            video = self._load_video(session, principal, video_id, lock=True)
            project = session.scalar(select(WorkspaceProjectModel).where(WorkspaceProjectModel.id == video.project_id))
            if project is None or not can_manage_project(principal.role, principal.user_id, project.created_by):
                raise AuthorizationError("当前角色不能归档该视频", code="video_write_forbidden")
            if video.status == "archived":
                return self._video_dict(session, video)
            video.status = "archived"
            video.archived_at = now
            video.archived_by = principal.user_id
            video.updated_at = now
            video.version += 1
            session.flush()
            append_outbox(
                session,
                new_event("VideoArchived", "WorkspaceVideo", video.id, video.version, principal.tenant_id,
                          {"budget_reset": False, "budget_preserved": True}),
            )
            return self._video_dict(session, video)

    def restore_video(self, principal: AuthContext, video_id: str) -> Dict[str, Any]:
        if not can_restore(principal.role):
            raise AuthorizationError("仅 Owner/Admin 可恢复归档视频", code="restore_forbidden")
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            video = self._load_video(session, principal, video_id, lock=True)
            if video.status == "active":
                return self._video_dict(session, video)
            video.status = "active"
            video.archived_at = None
            video.archived_by = None
            video.updated_at = now
            video.version += 1
            session.flush()
            return self._video_dict(session, video)

    # ---- media probing / uploads -------------------------------------------
    def _probe_media(self, path: os.PathLike, kind: str, extension: str) -> Dict[str, Any]:
        settings = get_settings()
        try:
            completed = subprocess.run(
                [
                    settings.ffprobe_path, "-v", "error", "-print_format", "json",
                    "-show_format", "-show_streams", str(path),
                ],
                capture_output=True, text=True, timeout=30, check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValidationError("FFprobe 无法探测该媒体文件", code="invalid_media", status_code=422) from exc
        if completed.returncode != 0:
            raise ValidationError(
                "文件内容不是有效媒体或与扩展名不匹配", code="invalid_media", status_code=422
            )
        try:
            probe = json.loads(completed.stdout)
            streams = probe.get("streams") or []
            fmt = probe.get("format") or {}
        except (ValueError, TypeError) as exc:
            raise ValidationError("FFprobe 输出无法解析", code="invalid_media", status_code=422) from exc
        if not streams:
            raise ValidationError("媒体文件没有可识别流", code="invalid_media", status_code=422)
        stream = None
        if kind == "video":
            stream = next((s for s in streams if s.get("codec_type") == "video"), None)
        elif kind == "audio":
            stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
        else:
            stream = next((s for s in streams if s.get("codec_type") == "video"), None)
        if stream is None:
            raise ValidationError("媒体流类型与文件扩展名不匹配", code="invalid_media", status_code=422)
        format_tokens = {token.strip() for token in str(fmt.get("format_name", "")).split(",") if token.strip()}
        codec = str(stream.get("codec_name", "")).lower()
        if extension in {".jpg", ".jpeg"}:
            compatible = codec in {"mjpeg", "jpeg"}
        elif extension == ".png":
            compatible = codec == "png"
        elif extension == ".webp":
            compatible = codec in {"webp", "libwebp"}
        elif extension == ".mp3":
            compatible = "mp3" in format_tokens
        elif extension == ".wav":
            compatible = "wav" in format_tokens
        elif extension == ".m4a":
            compatible = bool({"m4a", "mp4", "mov"} & format_tokens)
        else:
            compatible = bool({"mp4", "mov", "m4a", "3gp", "3g2", "mj2"} & format_tokens)
        if not compatible:
            raise ValidationError("媒体容器/编码与扩展名不匹配", code="invalid_media", status_code=422)
        duration_raw = fmt.get("duration") or stream.get("duration")
        duration = None
        try:
            if duration_raw not in {None, "N/A"}:
                duration = round(float(duration_raw), 4)
        except (ValueError, TypeError):
            duration = None
        bit_rate = None
        for raw in (stream.get("bit_rate"), fmt.get("bit_rate")):
            try:
                if raw not in {None, "N/A"}:
                    bit_rate = int(raw)
                    break
            except (ValueError, TypeError):
                continue
        metadata = {
            "ffprobe_format": fmt.get("format_name"),
            "duration_seconds": duration,
            "bit_rate": bit_rate,
            "codec_name": stream.get("codec_name"),
            "codec_type": stream.get("codec_type"),
            "format_long_name": fmt.get("format_long_name"),
        }
        if stream.get("width") is not None:
            metadata["width"] = int(stream["width"])
        if stream.get("height") is not None:
            metadata["height"] = int(stream["height"])
        if stream.get("sample_rate") is not None:
            try:
                metadata["sample_rate"] = int(stream["sample_rate"])
            except (ValueError, TypeError):
                pass
        if stream.get("channels") is not None:
            metadata["channels"] = int(stream["channels"])
        for key in ("r_frame_rate", "avg_frame_rate", "pix_fmt", "profile"):
            if stream.get(key) is not None:
                metadata[key] = stream[key]
        return metadata

    async def upload_asset(
        self,
        principal: AuthContext,
        project_id: str,
        upload: AsyncUpload,
        video_id: Optional[str] = None,
        name: Optional[str] = None,
    ) -> Dict[str, Any]:
        base, extension, kind, mime = classify_upload_filename(upload.filename or "")
        settings = get_settings()
        # Authorize before reading a potentially large file.
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            project = self._load_project_for_write(session, principal, project_id)
            if project.status != "active":
                raise ConflictError("归档项目不能上传素材", code="project_archived")
            if video_id is not None:
                video = self._load_video(session, principal, video_id)
                if video.project_id != project.id:
                    raise ValidationError("video_id 不属于目标项目", code="video_project_mismatch")
                if video.status != "active":
                    raise ConflictError("归档视频不能关联新素材", code="video_archived")
        temp_path = self.storage.new_temp_path()
        hasher = hashlib.sha256()
        size = 0
        created_new_blob = False
        object_key = ""
        try:
            with temp_path.open("wb") as target:
                while True:
                    chunk = await upload.read(1024 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    validate_upload_size(size, settings.max_upload_bytes)
                    hasher.update(chunk)
                    target.write(chunk)
                target.flush()
                os.fsync(target.fileno())
            validate_upload_size(size, settings.max_upload_bytes)
            metadata = self._probe_media(temp_path, kind, extension)
            digest = hasher.hexdigest()
            object_key = f"tenants/{principal.tenant_id}/assets/{digest[:2]}/{digest}{extension}"
            created_new_blob = self.storage.commit_temp(temp_path, object_key)
            now = self._now()
            with tenant_session(principal.tenant_id, principal.user_id) as session:
                project = self._load_project_for_write(session, principal, project_id, lock=True)
                if project.status != "active":
                    raise ConflictError("归档项目不能上传素材", code="project_archived")
                if video_id is not None:
                    video = self._load_video(session, principal, video_id)
                    if video.project_id != project.id or video.status != "active":
                        raise ConflictError("关联视频已归档或不属于该项目", code="video_unavailable")
                duplicates = session.scalar(
                    select(func.count()).select_from(WorkspaceAssetModel).where(
                        WorkspaceAssetModel.tenant_id == principal.tenant_id,
                        WorkspaceAssetModel.sha256 == digest,
                        WorkspaceAssetModel.size_bytes == size,
                        WorkspaceAssetModel.object_key == object_key,
                    )
                ) or 0
                normalized_name = (name or PurePosixPath(base).stem or base).strip()[:160]
                if not normalized_name:
                    normalized_name = base[:160]
                asset = WorkspaceAssetModel(
                    id=new_id(), tenant_id=principal.tenant_id, project_id=project.id,
                    video_id=video_id, name=normalized_name, original_filename=base,
                    media_type=mime, kind=kind, size_bytes=size, sha256=digest,
                    object_key=object_key, media_metadata=metadata, status="active",
                    source="local_upload", created_by=principal.user_id,
                    created_at=now, updated_at=now, version=1, current_version_id=None,
                )
                session.add(asset)
                session.flush()
                version = WorkspaceAssetVersionModel(
                    id=new_id(), tenant_id=principal.tenant_id, asset_id=asset.id,
                    version_number=1, name=normalized_name, original_filename=base,
                    media_type=mime, kind=kind, size_bytes=size, sha256=digest,
                    object_key=object_key, media_metadata=metadata,
                    created_by=principal.user_id, created_at=now,
                )
                session.add(version)
                session.flush()
                asset.current_version_id = version.id
                session.flush()
                append_outbox(
                    session,
                    new_event("AssetUploaded", "WorkspaceAsset", asset.id, asset.version, principal.tenant_id,
                              {"project_id": project.id, "kind": kind, "size_bytes": size, "sha256": digest,
                               "deduplicated": not created_new_blob or int(duplicates) > 0}),
                )
                return {
                    "asset": self._asset_dict(session, asset, now),
                    "deduplicated": (not created_new_blob) or int(duplicates) > 0,
                }
        finally:
            await upload.close()
            self.storage.discard(temp_path)

    async def upload_asset_version(
        self,
        principal: AuthContext,
        asset_id: str,
        upload: AsyncUpload,
        name: Optional[str] = None,
    ) -> Dict[str, Any]:
        base, extension, kind, mime = classify_upload_filename(upload.filename or "")
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            asset, project = self._load_asset(session, principal, asset_id)
            if not can_manage_asset(principal.role, principal.user_id, asset.created_by, project.created_by):
                raise AuthorizationError("当前角色不能上传该素材的新版本", code="asset_write_forbidden")
            if asset.status != "active" or project.status != "active":
                raise ConflictError("归档素材或项目不能上传新版本", code="asset_or_project_archived")
            if kind != asset.kind:
                raise ValidationError(
                    "新版本必须保持原素材类型", code="version_kind_mismatch",
                    status_code=422, details={"expected": asset.kind, "actual": kind},
                )
        settings = get_settings()
        temp_path = self.storage.new_temp_path()
        hasher = hashlib.sha256()
        size = 0
        created_new_blob = False
        try:
            with temp_path.open("wb") as target:
                while True:
                    chunk = await upload.read(1024 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    validate_upload_size(size, settings.max_upload_bytes)
                    hasher.update(chunk)
                    target.write(chunk)
                target.flush()
                os.fsync(target.fileno())
            validate_upload_size(size, settings.max_upload_bytes)
            metadata = self._probe_media(temp_path, kind, extension)
            digest = hasher.hexdigest()
            object_key = f"tenants/{principal.tenant_id}/assets/{digest[:2]}/{digest}{extension}"
            created_new_blob = self.storage.commit_temp(temp_path, object_key)
            now = self._now()
            with tenant_session(principal.tenant_id, principal.user_id) as session:
                asset, project = self._load_asset(session, principal, asset_id, lock=True)
                if not can_manage_asset(principal.role, principal.user_id, asset.created_by, project.created_by):
                    raise AuthorizationError("当前角色不能上传该素材的新版本", code="asset_write_forbidden")
                if asset.status != "active" or project.status != "active":
                    raise ConflictError("归档素材或项目不能上传新版本", code="asset_or_project_archived")
                if kind != asset.kind:
                    raise ValidationError(
                        "新版本必须保持原素材类型", code="version_kind_mismatch",
                        status_code=422, details={"expected": asset.kind, "actual": kind},
                    )
                duplicates = session.scalar(
                    select(func.count()).select_from(WorkspaceAssetVersionModel).where(
                        WorkspaceAssetVersionModel.tenant_id == principal.tenant_id,
                        WorkspaceAssetVersionModel.sha256 == digest,
                        WorkspaceAssetVersionModel.size_bytes == size,
                        WorkspaceAssetVersionModel.object_key == object_key,
                    )
                ) or 0
                normalized_name = (name or asset.name).strip()[:160]
                if not normalized_name:
                    normalized_name = asset.name
                next_number = int(
                    session.scalar(
                        select(func.max(WorkspaceAssetVersionModel.version_number)).where(
                            WorkspaceAssetVersionModel.asset_id == asset.id
                        )
                    ) or 0
                ) + 1
                version = WorkspaceAssetVersionModel(
                    id=new_id(), tenant_id=principal.tenant_id, asset_id=asset.id,
                    version_number=next_number, name=normalized_name, original_filename=base,
                    media_type=mime, kind=kind, size_bytes=size, sha256=digest,
                    object_key=object_key, media_metadata=metadata,
                    created_by=principal.user_id, created_at=now,
                )
                session.add(version)
                session.flush()
                asset.name = normalized_name
                asset.original_filename = base
                asset.media_type = mime
                asset.size_bytes = size
                asset.sha256 = digest
                asset.object_key = object_key
                asset.media_metadata = metadata
                asset.current_version_id = version.id
                asset.updated_at = now
                asset.version += 1
                session.flush()
                deduplicated = (not created_new_blob) or int(duplicates) > 0
                append_outbox(
                    session,
                    new_event("AssetVersionUploaded", "WorkspaceAsset", asset.id, asset.version, principal.tenant_id,
                              {"version_id": version.id, "version_number": next_number, "kind": kind,
                               "size_bytes": size, "sha256": digest, "deduplicated": deduplicated}),
                )
                return {
                    "asset": self._asset_dict(session, asset, now),
                    "version": self._version_dict(session, asset, version, now),
                    "deduplicated": deduplicated,
                }
        finally:
            await upload.close()
            self.storage.discard(temp_path)

    def list_asset_versions(
        self, principal: AuthContext, asset_id: str, limit: int, offset: int
    ) -> Dict[str, Any]:
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            asset, _project = self._load_asset(session, principal, asset_id)
            conditions = [
                WorkspaceAssetVersionModel.asset_id == asset.id,
                WorkspaceAssetVersionModel.tenant_id == principal.tenant_id,
            ]
            total = session.scalar(select(func.count()).select_from(WorkspaceAssetVersionModel).where(*conditions)) or 0
            rows = list(
                session.scalars(
                    select(WorkspaceAssetVersionModel).where(*conditions)
                    .order_by(WorkspaceAssetVersionModel.version_number.desc())
                    .limit(limit).offset(offset)
                )
            )
            return {
                "items": [self._version_dict(session, asset, row, now) for row in rows],
                "total": int(total), "limit": limit, "offset": offset,
            }

    def activate_asset_version(
        self, principal: AuthContext, asset_id: str, version_id: str
    ) -> Dict[str, Any]:
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            asset, project = self._load_asset(session, principal, asset_id, lock=True)
            if not can_manage_asset(principal.role, principal.user_id, asset.created_by, project.created_by):
                raise AuthorizationError("当前角色不能切换该素材版本", code="asset_write_forbidden")
            if asset.status != "active" or project.status != "active":
                raise ConflictError("归档素材或项目不能切换版本", code="asset_or_project_archived")
            version = self._load_asset_version(session, asset, version_id)
            if asset.current_version_id == version.id:
                return self._asset_dict(session, asset, now)
            asset.name = version.name
            asset.original_filename = version.original_filename
            asset.media_type = version.media_type
            asset.kind = version.kind
            asset.size_bytes = version.size_bytes
            asset.sha256 = version.sha256
            asset.object_key = version.object_key
            asset.media_metadata = version.media_metadata
            asset.current_version_id = version.id
            asset.updated_at = now
            asset.version += 1
            session.flush()
            append_outbox(
                session,
                new_event("AssetVersionActivated", "WorkspaceAsset", asset.id, asset.version, principal.tenant_id,
                          {"version_id": version.id, "version_number": version.version_number,
                           "object_mutated": False, "history_retained": True}),
            )
            return self._asset_dict(session, asset, now)

    def list_assets(
        self,
        principal: AuthContext,
        limit: int,
        offset: int,
        *,
        project_id: Optional[str] = None,
        kind: Optional[str] = None,
        status: str = "active",
        search: str = "",
    ) -> Dict[str, Any]:
        if status not in {"active", "archived", "all"}:
            raise ValidationError("素材状态筛选无效")
        if kind is not None and kind not in {"video", "audio", "image"}:
            raise ValidationError("素材类型筛选无效")
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            conditions = [WorkspaceAssetModel.tenant_id == principal.tenant_id]
            if principal.role == "creator":
                conditions.append(
                    or_(
                        WorkspaceProjectModel.created_by == principal.user_id,
                        WorkspaceAssetModel.created_by == principal.user_id,
                    )
                )
            if project_id:
                conditions.append(WorkspaceAssetModel.project_id == project_id)
            if kind:
                conditions.append(WorkspaceAssetModel.kind == kind)
            if status != "all":
                conditions.append(WorkspaceAssetModel.status == status)
            term = search.strip()
            if term:
                like = f"%{term}%"
                conditions.append(
                    or_(WorkspaceAssetModel.name.ilike(like), WorkspaceAssetModel.original_filename.ilike(like))
                )
            base = (
                select(WorkspaceAssetModel, WorkspaceProjectModel)
                .join(WorkspaceProjectModel, WorkspaceProjectModel.id == WorkspaceAssetModel.project_id)
                .where(*conditions)
            )
            total = session.scalar(
                select(func.count()).select_from(WorkspaceAssetModel)
                .join(WorkspaceProjectModel, WorkspaceProjectModel.id == WorkspaceAssetModel.project_id)
                .where(*conditions)
            ) or 0
            rows = session.execute(
                base.order_by(WorkspaceAssetModel.created_at.desc(), WorkspaceAssetModel.id.desc())
                .limit(limit).offset(offset)
            ).all()
            return {
                "items": [self._asset_dict(session, asset, now) for asset, _project in rows],
                "total": int(total), "limit": limit, "offset": offset,
            }

    def get_asset(self, principal: AuthContext, asset_id: str) -> Dict[str, Any]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            asset, _project = self._load_asset(session, principal, asset_id)
            return self._asset_dict(session, asset)

    def update_asset(self, principal: AuthContext, asset_id: str, changes: Dict[str, Any]) -> Dict[str, Any]:
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            asset, project = self._load_asset(session, principal, asset_id, lock=True)
            if not can_manage_asset(principal.role, principal.user_id, asset.created_by, project.created_by):
                raise AuthorizationError("当前角色不能修改该素材", code="asset_write_forbidden")
            if asset.status == "archived" or project.status == "archived":
                raise ConflictError("归档状态不能编辑，请先恢复", code="asset_or_project_archived")
            if "name" in changes:
                name = str(changes["name"]).strip()
                if not name or len(name) > 160:
                    raise ValidationError("素材名称长度必须在 1..160 之间")
                asset.name = name
            if "video_id" in changes:
                new_video_id = changes["video_id"]
                if new_video_id is not None:
                    video = self._load_video(session, principal, str(new_video_id))
                    if video.project_id != asset.project_id or video.status != "active":
                        raise ValidationError("关联视频不属于素材所在项目或已归档", code="video_project_mismatch")
                asset.video_id = new_video_id
            asset.updated_at = now
            asset.version += 1
            session.flush()
            return self._asset_dict(session, asset, now)

    def archive_asset(self, principal: AuthContext, asset_id: str) -> Dict[str, Any]:
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            asset, project = self._load_asset(session, principal, asset_id, lock=True)
            if not can_manage_asset(principal.role, principal.user_id, asset.created_by, project.created_by):
                raise AuthorizationError("当前角色不能归档该素材", code="asset_write_forbidden")
            if asset.status == "archived":
                return self._asset_dict(session, asset, now)
            asset.status = "archived"
            asset.archived_at = now
            asset.archived_by = principal.user_id
            asset.updated_at = now
            asset.version += 1
            session.flush()
            append_outbox(
                session,
                new_event("AssetArchived", "WorkspaceAsset", asset.id, asset.version, principal.tenant_id,
                          {"blob_retained": True}),
            )
            return self._asset_dict(session, asset, now)

    def restore_asset(self, principal: AuthContext, asset_id: str) -> Dict[str, Any]:
        if not can_restore(principal.role):
            raise AuthorizationError("仅 Owner/Admin 可恢复归档素材", code="restore_forbidden")
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            asset, _project = self._load_asset(session, principal, asset_id, lock=True)
            if asset.status == "active":
                return self._asset_dict(session, asset, now)
            asset.status = "active"
            asset.archived_at = None
            asset.archived_by = None
            asset.updated_at = now
            asset.version += 1
            session.flush()
            return self._asset_dict(session, asset, now)

    def asset_content(
        self, principal: AuthContext, asset_id: str, version_id: Optional[str] = None
    ) -> Tuple[Any, str, str, str, int]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            asset, _project = self._load_asset(session, principal, asset_id)
            version = self._load_asset_version(session, asset, version_id)
            path = self.storage.resolve(version.object_key)
            return path, version.media_type, version.original_filename, version.sha256, version.size_bytes

    # ---- video sources (M1.1) ----------------------------------------------
    def _video_for_write(
        self, session: Session, principal: AuthContext, video_id: str, *, lock: bool = False
    ) -> Tuple[WorkspaceVideoModel, WorkspaceProjectModel]:
        video = self._load_video(session, principal, video_id, lock=lock)
        project = session.scalar(
            select(WorkspaceProjectModel).where(WorkspaceProjectModel.id == video.project_id)
        )
        if project is None or not can_manage_project(principal.role, principal.user_id, project.created_by):
            raise AuthorizationError("当前角色不能管理该视频来源", code="source_write_forbidden")
        if video.status != "active" or project.status != "active":
            raise ConflictError("归档视频或项目不能编辑来源", code="video_or_project_archived")
        return video, project

    def _load_source(
        self, session: Session, principal: AuthContext, source_id: str, *, lock: bool = False
    ) -> Tuple[VideoSourceModel, WorkspaceVideoModel, WorkspaceProjectModel]:
        stmt = select(VideoSourceModel).where(
            VideoSourceModel.id == source_id,
            VideoSourceModel.tenant_id == principal.tenant_id,
        )
        if lock:
            stmt = stmt.with_for_update()
        source = session.scalar(stmt)
        if source is None:
            raise NotFoundError("视频来源不存在", code="video_source_not_found")
        video, project = self._video_for_write(session, principal, source.video_id)
        return source, video, project

    def _source_dict(self, session: Session, source: VideoSourceModel) -> Dict[str, Any]:
        version = session.scalar(
            select(WorkspaceAssetVersionModel).where(
                WorkspaceAssetVersionModel.id == source.asset_version_id,
                WorkspaceAssetVersionModel.asset_id == source.asset_id,
            )
        )
        if version is None:
            raise NotFoundError("来源引用的素材版本不存在", code="asset_version_not_found")
        return {
            "id": source.id,
            "video_id": source.video_id,
            "asset_id": source.asset_id,
            "asset_version_id": source.asset_version_id,
            "role": source.role,
            "sort_order": source.sort_order,
            "created_by": source.created_by,
            "created_at": _iso(source.created_at),
            "asset_name": version.name,
            "original_filename": version.original_filename,
            "kind": version.kind,
            "media_type": version.media_type,
            "version_number": version.version_number,
            "sha256": version.sha256,
            "size_bytes": version.size_bytes,
        }

    def _resolve_source_version(
        self, session: Session, principal: AuthContext, asset_id: str, version_id: Optional[str]
    ) -> Tuple[WorkspaceAssetModel, WorkspaceAssetVersionModel]:
        asset, project = self._load_asset(session, principal, asset_id)
        if asset.status != "active" or project.status != "active":
            raise ConflictError("归档素材或项目不能加入视频来源", code="asset_or_project_archived")
        version = self._load_asset_version(session, asset, version_id)
        return asset, version

    def list_video_sources(
        self, principal: AuthContext, video_id: str, limit: int, offset: int
    ) -> Dict[str, Any]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            self._load_video(session, principal, video_id)
            conditions = [
                VideoSourceModel.video_id == video_id,
                VideoSourceModel.tenant_id == principal.tenant_id,
            ]
            total = session.scalar(select(func.count()).select_from(VideoSourceModel).where(*conditions)) or 0
            rows = list(
                session.scalars(
                    select(VideoSourceModel).where(*conditions)
                    .order_by(VideoSourceModel.sort_order.asc(), VideoSourceModel.created_at.asc(), VideoSourceModel.id.asc())
                    .limit(limit).offset(offset)
                )
            )
            return {
                "items": [self._source_dict(session, row) for row in rows],
                "total": int(total), "limit": limit, "offset": offset,
            }

    def add_video_source(
        self, principal: AuthContext, video_id: str, *,
        asset_id: str, role: str, asset_version_id: Optional[str] = None,
        sort_order: Optional[int] = None,
    ) -> Dict[str, Any]:
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            video, _project = self._video_for_write(session, principal, video_id, lock=True)
            _asset, version = self._resolve_source_version(session, principal, asset_id, asset_version_id)
            validate_source_role_kind(role, version.kind)
            duplicate = session.scalar(
                select(func.count()).select_from(VideoSourceModel).where(
                    VideoSourceModel.video_id == video.id,
                    VideoSourceModel.asset_id == asset_id,
                    VideoSourceModel.asset_version_id == version.id,
                    VideoSourceModel.role == role,
                )
            ) or 0
            if duplicate:
                raise ConflictError("该素材版本已以此角色加入视频来源", code="video_source_duplicate")
            if sort_order is not None and sort_order < 0:
                raise ValidationError("来源排序值必须为非负整数", code="invalid_source_sort")
            if sort_order is None:
                current_max = session.scalar(
                    select(func.max(VideoSourceModel.sort_order)).where(VideoSourceModel.video_id == video.id)
                )
                sort_order = (int(current_max) if current_max is not None else -1) + 1
            else:
                session.execute(
                    sa_update(VideoSourceModel)
                    .where(
                        VideoSourceModel.video_id == video.id,
                        VideoSourceModel.sort_order >= sort_order,
                    )
                    .values(sort_order=VideoSourceModel.sort_order + 1)
                )
            source = VideoSourceModel(
                id=new_id(), tenant_id=principal.tenant_id, video_id=video.id,
                asset_id=asset_id, asset_version_id=version.id, role=role,
                sort_order=sort_order, created_by=principal.user_id, created_at=now,
            )
            session.add(source)
            session.flush()
            append_outbox(
                session,
                new_event("VideoSourceAdded", "VideoSource", source.id, 1, principal.tenant_id,
                          {"video_id": video.id, "asset_id": asset_id, "asset_version_id": version.id,
                           "role": role, "sort_order": sort_order}),
            )
            return self._source_dict(session, source)

    def update_video_source(
        self, principal: AuthContext, source_id: str, changes: Dict[str, Any]
    ) -> Dict[str, Any]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            source, _video, _project = self._load_source(session, principal, source_id, lock=True)
            role = str(changes.get("role", source.role))
            version_id = changes.get("asset_version_id", source.asset_version_id)
            if version_id != source.asset_version_id:
                _asset, version = self._resolve_source_version(session, principal, source.asset_id, str(version_id))
            else:
                version = session.scalar(
                    select(WorkspaceAssetVersionModel).where(
                        WorkspaceAssetVersionModel.id == source.asset_version_id,
                        WorkspaceAssetVersionModel.asset_id == source.asset_id,
                        WorkspaceAssetVersionModel.tenant_id == source.tenant_id,
                    )
                )
                if version is None:
                    raise NotFoundError("来源引用的素材版本不存在", code="asset_version_not_found")
            validate_source_role_kind(role, version.kind)
            duplicate = session.scalar(
                select(func.count()).select_from(VideoSourceModel).where(
                    VideoSourceModel.video_id == source.video_id,
                    VideoSourceModel.asset_id == source.asset_id,
                    VideoSourceModel.asset_version_id == version.id,
                    VideoSourceModel.role == role,
                    VideoSourceModel.id != source.id,
                )
            ) or 0
            if duplicate:
                raise ConflictError("该素材版本已以此角色加入视频来源", code="video_source_duplicate")
            source.role = role
            source.asset_version_id = version.id
            if "sort_order" in changes and changes["sort_order"] is not None:
                sort_order = int(changes["sort_order"])
                if sort_order < 0:
                    raise ValidationError("来源排序值必须为非负整数", code="invalid_source_sort")
                source.sort_order = sort_order
            session.flush()
            return self._source_dict(session, source)

    def remove_video_source(self, principal: AuthContext, source_id: str) -> Dict[str, Any]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            source, _video, _project = self._load_source(session, principal, source_id, lock=True)
            result = self._source_dict(session, source)
            video_id = source.video_id
            session.delete(source)
            session.flush()
            remaining = list(
                session.scalars(
                    select(VideoSourceModel).where(VideoSourceModel.video_id == video_id)
                    .order_by(VideoSourceModel.sort_order.asc(), VideoSourceModel.created_at.asc(), VideoSourceModel.id.asc())
                )
            )
            for index, row in enumerate(remaining):
                row.sort_order = index
            session.flush()
            return {"id": result["id"], "video_id": video_id, "removed": True}

    def reorder_video_sources(
        self, principal: AuthContext, video_id: str, source_ids: List[str]
    ) -> List[Dict[str, Any]]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            self._video_for_write(session, principal, video_id, lock=True)
            rows = list(
                session.scalars(
                    select(VideoSourceModel).where(
                        VideoSourceModel.video_id == video_id,
                        VideoSourceModel.tenant_id == principal.tenant_id,
                    ).order_by(VideoSourceModel.sort_order.asc(), VideoSourceModel.created_at.asc(), VideoSourceModel.id.asc())
                )
            )
            current_ids = [row.id for row in rows]
            if len(source_ids) != len(set(source_ids)) or set(source_ids) != set(current_ids):
                raise ConflictError(
                    "来源顺序必须完整包含该视频当前全部来源且无重复", code="source_order_mismatch",
                    details={"expected_count": len(current_ids), "provided_count": len(source_ids)},
                )
            by_id = {row.id: row for row in rows}
            for index, source_id in enumerate(source_ids):
                by_id[source_id].sort_order = index
            session.flush()
            return [self._source_dict(session, by_id[source_id]) for source_id in source_ids]

    # ---- members -----------------------------------------------------------
    def list_members(self, principal: AuthContext) -> List[Dict[str, Any]]:
        if not can_manage_members(principal.role):
            raise AuthorizationError("仅 Owner/Admin 可查看成员管理", code="members_forbidden")
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            rows = session.execute(
                select(MembershipModel, UserModel)
                .join(UserModel, UserModel.id == MembershipModel.user_id)
                .where(MembershipModel.tenant_id == principal.tenant_id)
                .order_by(MembershipModel.created_at, MembershipModel.id)
            ).all()
            return [self._member_dict(membership, user) for membership, user in rows]

    def _active_owner_count(self, session: Session, tenant_id: str) -> int:
        return int(
            session.scalar(
                select(func.count()).select_from(MembershipModel).where(
                    MembershipModel.tenant_id == tenant_id,
                    MembershipModel.role == "owner",
                    MembershipModel.status == "active",
                )
            )
            or 0
        )

    def update_member_role(self, principal: AuthContext, membership_id: str, role: str) -> Dict[str, Any]:
        if not can_manage_members(principal.role):
            raise AuthorizationError("仅 Owner/Admin 可修改成员角色", code="members_forbidden")
        if role not in ROLES:
            raise ValidationError("角色无效", code="invalid_role")
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            membership = session.scalar(
                select(MembershipModel).where(
                    MembershipModel.id == membership_id,
                    MembershipModel.tenant_id == principal.tenant_id,
                ).with_for_update()
            )
            if membership is None:
                raise NotFoundError("成员不存在", code="member_not_found")
            user = session.scalar(select(UserModel).where(UserModel.id == membership.user_id))
            if user is None:
                raise NotFoundError("成员用户不存在", code="member_not_found")
            if membership.user_id == principal.user_id:
                raise ConflictError("不能修改自己的角色", code="cannot_change_own_role")
            if membership.status != "active":
                raise ConflictError("已移除成员不能修改角色", code="member_disabled")
            if (membership.role == "owner" or role == "owner") and not can_assign_owner(principal.role):
                raise AuthorizationError("仅 Owner 可授予或撤销 Owner 角色", code="owner_role_forbidden")
            if membership.role == "owner" and role != "owner" and self._active_owner_count(session, principal.tenant_id) <= 1:
                raise ConflictError("租户至少需要保留一名 active Owner", code="last_owner_required")
            membership.role = role
            membership.updated_at = now
            session.flush()
            return self._member_dict(membership, user)

    def disable_member(self, principal: AuthContext, membership_id: str) -> Dict[str, Any]:
        if not can_manage_members(principal.role):
            raise AuthorizationError("仅 Owner/Admin 可移除成员", code="members_forbidden")
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            membership = session.scalar(
                select(MembershipModel).where(
                    MembershipModel.id == membership_id,
                    MembershipModel.tenant_id == principal.tenant_id,
                ).with_for_update()
            )
            if membership is None:
                raise NotFoundError("成员不存在", code="member_not_found")
            user = session.scalar(select(UserModel).where(UserModel.id == membership.user_id))
            if user is None:
                raise NotFoundError("成员用户不存在", code="member_not_found")
            if membership.user_id == principal.user_id:
                raise ConflictError("不能移除自己", code="cannot_remove_self")
            if membership.role == "owner" and not can_assign_owner(principal.role):
                raise AuthorizationError("仅 Owner 可移除 Owner", code="owner_role_forbidden")
            if membership.role == "owner" and membership.status == "active" and self._active_owner_count(session, principal.tenant_id) <= 1:
                raise ConflictError("租户至少需要保留一名 active Owner", code="last_owner_required")
            if membership.status == "disabled":
                return self._member_dict(membership, user)
            membership.status = "disabled"
            membership.updated_at = now
            tokens = list(
                session.scalars(
                    select(RefreshTokenModel).where(
                        RefreshTokenModel.tenant_id == principal.tenant_id,
                        RefreshTokenModel.membership_id == membership.id,
                        RefreshTokenModel.revoked_at.is_(None),
                    )
                )
            )
            for token in tokens:
                token.revoked_at = now
            session.flush()
            return self._member_dict(membership, user)


workspace_service = WorkspaceService()
