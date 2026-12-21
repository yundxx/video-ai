from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow
from app.shared_kernel.ids import new_id


class AuthorizationGrantModel(Base):
    __tablename__ = "authorization_grants"
    __table_args__ = (
        CheckConstraint("status IN ('active','revoked')", name="ck_authorization_grants_status"),
        CheckConstraint(
            "subject_type IN ('person','voice','asset','other')",
            name="ck_authorization_grants_subject_type",
        ),
        CheckConstraint(
            "valid_until IS NULL OR valid_until > valid_from", name="ck_authorization_grants_window"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True, nullable=False)
    asset_id: Mapped[str] = mapped_column(ForeignKey("workspace_assets.id"), index=True, nullable=False)
    asset_version_id: Mapped[str] = mapped_column(
        ForeignKey("workspace_asset_versions.id"), index=True, nullable=False
    )
    subject_type: Mapped[str] = mapped_column(String(16), nullable=False)
    subject_name: Mapped[str] = mapped_column(String(160), nullable=False)
    scopes: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    evidence_ref: Mapped[str] = mapped_column(String(500), nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    granted_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    revoked_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    revoke_reason: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuthorizationGrantEventModel(Base):
    __tablename__ = "authorization_grant_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('granted','revoked')", name="ck_authorization_events_type"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True, nullable=False)
    grant_id: Mapped[str] = mapped_column(
        ForeignKey("authorization_grants.id"), index=True, nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    snapshot: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
