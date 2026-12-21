from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.contexts.rights_governance.adapters.models import (
    AuthorizationGrantEventModel,
    AuthorizationGrantModel,
)
from app.contexts.rights_governance.domain.authorization import (
    effective_grant_status,
    normalize_scopes,
    validate_subject,
    validate_validity,
)
from app.contexts.workspace_assets.adapters.persistence.workspace_models import (
    WorkspaceAssetModel,
    WorkspaceAssetVersionModel,
    WorkspaceProjectModel,
)
from app.contexts.workspace_assets.domain.workspace import can_manage_rights
from app.platform.messaging.outbox import append_outbox
from app.platform.persistence.context import tenant_session
from app.shared_kernel.clock import ensure_utc, utcnow
from app.shared_kernel.errors import AuthorizationError, ConflictError, NotFoundError, ValidationError
from app.shared_kernel.events import new_event
from app.shared_kernel.ids import new_id
from app.shared_kernel.principal import AuthContext


def _iso(value: Optional[datetime]) -> Optional[str]:
    return None if value is None else ensure_utc(value).isoformat()


class AuthorizationService:
    def __init__(self, clock=utcnow) -> None:
        self._clock = clock

    def _now(self) -> datetime:
        return ensure_utc(self._clock())

    def _load_asset(
        self, session: Session, principal: AuthContext, asset_id: str
    ) -> tuple[WorkspaceAssetModel, WorkspaceProjectModel]:
        asset = session.scalar(
            select(WorkspaceAssetModel).where(
                WorkspaceAssetModel.id == asset_id,
                WorkspaceAssetModel.tenant_id == principal.tenant_id,
            )
        )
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

    def _version_for_grant(
        self, session: Session, row: AuthorizationGrantModel
    ) -> WorkspaceAssetVersionModel:
        version = session.scalar(
            select(WorkspaceAssetVersionModel).where(
                WorkspaceAssetVersionModel.id == row.asset_version_id,
                WorkspaceAssetVersionModel.asset_id == row.asset_id,
                WorkspaceAssetVersionModel.tenant_id == row.tenant_id,
            )
        )
        if version is None:
            raise NotFoundError("授权绑定的素材版本不存在", code="asset_version_not_found")
        return version

    def _grant_dict(
        self, row: AuthorizationGrantModel, now: datetime, version_number: Optional[int] = None
    ) -> Dict[str, Any]:
        return {
            "id": row.id,
            "asset_id": row.asset_id,
            "asset_version_id": row.asset_version_id,
            "version_number": version_number,
            "subject_type": row.subject_type,
            "subject_name": row.subject_name,
            "scopes": list(row.scopes or []),
            "valid_from": _iso(row.valid_from),
            "valid_until": _iso(row.valid_until),
            "evidence_ref": row.evidence_ref,
            "notes": row.notes,
            "status": effective_grant_status(
                revoked=row.status == "revoked",
                valid_from=row.valid_from,
                valid_until=row.valid_until,
                now=now,
            ),
            "record_status": row.status,
            "granted_by": row.granted_by,
            "revoked_by": row.revoked_by,
            "revoked_at": _iso(row.revoked_at),
            "revoke_reason": row.revoke_reason,
            "created_at": _iso(row.created_at),
            "updated_at": _iso(row.updated_at),
        }

    @staticmethod
    def _snapshot(row: AuthorizationGrantModel, now: datetime) -> Dict[str, Any]:
        return {
            "asset_id": row.asset_id,
            "asset_version_id": row.asset_version_id,
            "subject_type": row.subject_type,
            "subject_name": row.subject_name,
            "scopes": list(row.scopes or []),
            "valid_from": _iso(row.valid_from),
            "valid_until": _iso(row.valid_until),
            "evidence_ref": row.evidence_ref,
            "notes": row.notes,
            "record_status": row.status,
            "snapshot_at": _iso(now),
        }

    def list_authorizations(
        self, principal: AuthContext, asset_id: str, version_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            asset, _project = self._load_asset(session, principal, asset_id)
            target_version_id = version_id or asset.current_version_id
            version = session.scalar(
                select(WorkspaceAssetVersionModel).where(
                    WorkspaceAssetVersionModel.id == target_version_id,
                    WorkspaceAssetVersionModel.asset_id == asset.id,
                    WorkspaceAssetVersionModel.tenant_id == principal.tenant_id,
                )
            )
            if version is None:
                raise NotFoundError("素材版本不存在", code="asset_version_not_found")
            rows = list(
                session.scalars(
                    select(AuthorizationGrantModel)
                    .where(
                        AuthorizationGrantModel.asset_id == asset_id,
                        AuthorizationGrantModel.asset_version_id == version.id,
                        AuthorizationGrantModel.tenant_id == principal.tenant_id,
                    )
                    .order_by(AuthorizationGrantModel.created_at.desc(), AuthorizationGrantModel.id.desc())
                )
            )
            return [self._grant_dict(row, now, version.version_number) for row in rows]

    def create_authorization(
        self,
        principal: AuthContext,
        asset_id: str,
        *,
        subject_type: str,
        subject_name: str,
        scopes: List[str],
        valid_from: Optional[datetime],
        valid_until: Optional[datetime],
        evidence_ref: str,
        notes: str = "",
        asset_version_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not can_manage_rights(principal.role):
            raise AuthorizationError("仅 Owner/Admin/Reviewer 可登记素材授权", code="rights_write_forbidden")
        clean_type, clean_name = validate_subject(subject_type, subject_name)
        normalized_scopes = list(normalize_scopes(scopes))
        now = self._now()
        start, end = validate_validity(valid_from or now, valid_until)
        evidence = evidence_ref.strip()
        if not evidence or len(evidence) > 500:
            raise ValidationError("必须提供 1..500 字符的授权证据引用", code="authorization_evidence_required")
        if len(notes) > 2000:
            raise ValidationError("授权备注过长")
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            asset, project = self._load_asset(session, principal, asset_id)
            if asset.status != "active" or project.status != "active":
                raise ConflictError("归档素材或项目不能新增授权", code="asset_archived")
            target_version_id = asset_version_id or asset.current_version_id
            version = session.scalar(
                select(WorkspaceAssetVersionModel).where(
                    WorkspaceAssetVersionModel.id == target_version_id,
                    WorkspaceAssetVersionModel.asset_id == asset.id,
                    WorkspaceAssetVersionModel.tenant_id == principal.tenant_id,
                )
            )
            if version is None:
                raise NotFoundError("素材版本不存在", code="asset_version_not_found")
            grant = AuthorizationGrantModel(
                id=new_id(),
                tenant_id=principal.tenant_id,
                asset_id=asset.id,
                asset_version_id=version.id,
                subject_type=clean_type,
                subject_name=clean_name,
                scopes=normalized_scopes,
                valid_from=start,
                valid_until=end,
                evidence_ref=evidence,
                notes=notes,
                status="active",
                granted_by=principal.user_id,
                created_at=now,
                updated_at=now,
            )
            session.add(grant)
            session.flush()
            session.add(
                AuthorizationGrantEventModel(
                    id=new_id(),
                    tenant_id=principal.tenant_id,
                    grant_id=grant.id,
                    event_type="granted",
                    actor_id=principal.user_id,
                    occurred_at=now,
                    snapshot=self._snapshot(grant, now),
                )
            )
            append_outbox(
                session,
                new_event("AuthorizationGranted", "AuthorizationGrant", grant.id, 1, principal.tenant_id,
                          {"asset_id": asset.id, "asset_version_id": version.id,
                           "scopes": normalized_scopes, "valid_until": _iso(end)}),
            )
            return self._grant_dict(grant, now, version.version_number)

    def revoke_authorization(
        self, principal: AuthContext, grant_id: str, reason: str = ""
    ) -> Dict[str, Any]:
        if not can_manage_rights(principal.role):
            raise AuthorizationError("仅 Owner/Admin/Reviewer 可撤销素材授权", code="rights_write_forbidden")
        if len(reason) > 500:
            raise ValidationError("撤销原因过长")
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            grant = session.scalar(
                select(AuthorizationGrantModel)
                .where(
                    AuthorizationGrantModel.id == grant_id,
                    AuthorizationGrantModel.tenant_id == principal.tenant_id,
                )
                .with_for_update()
            )
            if grant is None:
                raise NotFoundError("授权记录不存在", code="authorization_not_found")
            self._load_asset(session, principal, grant.asset_id)
            version = self._version_for_grant(session, grant)
            if grant.status == "revoked":
                return self._grant_dict(grant, now, version.version_number)
            grant.status = "revoked"
            grant.revoked_by = principal.user_id
            grant.revoked_at = now
            grant.revoke_reason = reason.strip() or None
            grant.updated_at = now
            session.flush()
            session.add(
                AuthorizationGrantEventModel(
                    id=new_id(),
                    tenant_id=principal.tenant_id,
                    grant_id=grant.id,
                    event_type="revoked",
                    actor_id=principal.user_id,
                    occurred_at=now,
                    snapshot=self._snapshot(grant, now),
                )
            )
            append_outbox(
                session,
                new_event("AuthorizationRevoked", "AuthorizationGrant", grant.id, 2, principal.tenant_id,
                          {"asset_id": grant.asset_id, "asset_version_id": grant.asset_version_id,
                           "reason": grant.revoke_reason}),
            )
            return self._grant_dict(grant, now, version.version_number)


authorization_service = AuthorizationService()
