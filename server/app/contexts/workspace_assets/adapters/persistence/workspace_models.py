from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow
from app.shared_kernel.ids import new_id


class WorkspaceProjectModel(Base):
    __tablename__ = "workspace_projects"
    __table_args__ = (
        CheckConstraint("status IN ('active','archived')", name="ck_workspace_projects_status"),
        CheckConstraint("version >= 0", name="ck_workspace_projects_version"),
        UniqueConstraint("tenant_id", "id", name="uq_workspace_projects_tenant_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    updated_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    archived_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class WorkspaceVideoModel(Base):
    __tablename__ = "workspace_videos"
    __table_args__ = (
        CheckConstraint("status IN ('active','archived')", name="ck_workspace_videos_status"),
        CheckConstraint("version >= 0", name="ck_workspace_videos_version"),
        CheckConstraint(
            "target_duration_seconds IS NULL OR (target_duration_seconds >= 1 AND target_duration_seconds <= 3600)",
            name="ck_workspace_videos_duration",
        ),
        CheckConstraint("aspect_ratio IN ('9:16','16:9','1:1')", name="ck_workspace_videos_aspect"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("workspace_projects.id"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    target_duration_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    aspect_ratio: Mapped[str] = mapped_column(String(8), default="9:16", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    archived_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class WorkspaceAssetModel(Base):
    __tablename__ = "workspace_assets"
    __table_args__ = (
        CheckConstraint("status IN ('active','archived')", name="ck_workspace_assets_status"),
        CheckConstraint("kind IN ('video','audio','image')", name="ck_workspace_assets_kind"),
        CheckConstraint("size_bytes > 0", name="ck_workspace_assets_size"),
        CheckConstraint("version >= 0", name="ck_workspace_assets_version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("workspace_projects.id"), index=True, nullable=False
    )
    video_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    media_type: Mapped[str] = mapped_column(String(120), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    object_key: Mapped[str] = mapped_column(String(500), nullable=False)
    media_metadata: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="local_upload", nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    archived_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
