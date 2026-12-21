"""frozen baseline: create the original eighteen scaffold tables

Revision ID: 0001_initial
Revises:

This revision deliberately contains a frozen copy of the original schema. It must not import
live ORM models: later milestones add tables/columns in their own revisions.
"""
from __future__ import annotations

from alembic import op
from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    Text,
)

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

metadata = MetaData()

Table(
    "users",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("email", String(255), nullable=False, unique=True, index=True),
    Column("display_name", String(120), nullable=False),
    Column("created_at", DateTime, nullable=False),
)
Table(
    "projects",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("name", String(160), nullable=False, unique=True, index=True),
    Column("description", Text, nullable=False),
    Column("owner_id", String(36), ForeignKey("users.id"), nullable=True),
    Column("status", String(32), nullable=False),
    Column("created_at", DateTime, nullable=False),
    Column("updated_at", DateTime, nullable=False),
)
Table(
    "videos",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("project_id", String(36), ForeignKey("projects.id"), nullable=False, index=True),
    Column("source_uri", Text, nullable=False),
    Column("duration_seconds", Float, nullable=True),
    Column("metadata", JSON, nullable=False),
    Column("created_at", DateTime, nullable=False),
)
Table(
    "analyses",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("video_id", String(36), ForeignKey("videos.id"), nullable=False, index=True),
    Column("kind", String(64), nullable=False),
    Column("result", JSON, nullable=False),
    Column("status", String(32), nullable=False),
    Column("created_at", DateTime, nullable=False),
)
Table(
    "assets",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("project_id", String(36), ForeignKey("projects.id"), nullable=False, index=True),
    Column("uri", Text, nullable=False),
    Column("media_type", String(120), nullable=False),
    Column("checksum", String(128), nullable=True),
    Column("metadata", JSON, nullable=False),
    Column("created_at", DateTime, nullable=False),
)
Table(
    "video_assets",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("video_id", String(36), ForeignKey("videos.id"), nullable=False, index=True),
    Column("asset_id", String(36), ForeignKey("assets.id"), nullable=False, index=True),
    Column("role", String(64), nullable=False),
)
Table(
    "scripts",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("project_id", String(36), ForeignKey("projects.id"), nullable=False, index=True),
    Column("content", Text, nullable=False),
    Column("version", Integer, nullable=False),
    Column("status", String(32), nullable=False),
    Column("created_at", DateTime, nullable=False),
)
Table(
    "renders",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("project_id", String(36), ForeignKey("projects.id"), nullable=False, index=True),
    Column("input_payload", JSON, nullable=False),
    Column("output_uri", Text, nullable=True),
    Column("status", String(32), nullable=False),
    Column("created_at", DateTime, nullable=False),
)
Table(
    "authorizations",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("project_id", String(36), ForeignKey("projects.id"), nullable=False, index=True),
    Column("subject", String(160), nullable=False),
    Column("scope", String(160), nullable=False),
    Column("granted", Boolean, nullable=False),
    Column("created_at", DateTime, nullable=False),
)
Table(
    "workflows",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("project_id", String(36), ForeignKey("projects.id"), nullable=False, index=True),
    Column("name", String(160), nullable=False),
    Column("description", Text, nullable=False),
    Column("stage_code", String(8), nullable=True, index=True),
    Column("config", JSON, nullable=False),
    Column("status", String(32), nullable=False),
    Column("created_at", DateTime, nullable=False),
    Column("updated_at", DateTime, nullable=False),
)
Table(
    "tasks",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("workflow_id", String(36), ForeignKey("workflows.id"), nullable=False, index=True),
    Column("name", String(160), nullable=False),
    Column("task_type", String(120), nullable=False),
    Column("adapter", String(64), nullable=False),
    Column("status", String(32), nullable=False, index=True),
    Column("input_payload", JSON, nullable=False),
    Column("output_payload", JSON, nullable=False),
    Column("error_message", Text, nullable=True),
    Column("attempts", Integer, nullable=False),
    Column("timeout_seconds", Integer, nullable=False),
    Column("created_at", DateTime, nullable=False),
    Column("started_at", DateTime, nullable=True),
    Column("finished_at", DateTime, nullable=True),
    Column("updated_at", DateTime, nullable=False),
)
Table(
    "reviews",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("project_id", String(36), ForeignKey("projects.id"), nullable=False, index=True),
    Column("video_id", String(36), ForeignKey("videos.id"), nullable=True),
    Column("reviewer", String(160), nullable=False),
    Column("decision", String(32), nullable=False),
    Column("notes", Text, nullable=False),
    Column("created_at", DateTime, nullable=False),
)
Table(
    "accounts",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("project_id", String(36), ForeignKey("projects.id"), nullable=False, index=True),
    Column("provider", String(64), nullable=False),
    Column("external_account_id", String(160), nullable=False),
    Column("secret_ref", String(255), nullable=True),
    Column("created_at", DateTime, nullable=False),
)
Table(
    "execution_nodes",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("name", String(160), nullable=False),
    Column("backend", String(64), nullable=False),
    Column("endpoint", Text, nullable=True),
    Column("capabilities", JSON, nullable=False),
    Column("status", String(32), nullable=False),
)
Table(
    "task_logs",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("task_id", String(36), ForeignKey("tasks.id"), nullable=False, index=True),
    Column("level", String(16), nullable=False),
    Column("message", Text, nullable=False),
    Column("context", JSON, nullable=False),
    Column("created_at", DateTime, nullable=False),
)
Table(
    "cost_records",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("project_id", String(36), ForeignKey("projects.id"), nullable=False, index=True),
    Column("task_id", String(36), ForeignKey("tasks.id"), nullable=True),
    Column("provider", String(64), nullable=False),
    Column("amount", Float, nullable=False),
    Column("currency", String(8), nullable=False),
    Column("created_at", DateTime, nullable=False),
)
Table(
    "publish_jobs",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("project_id", String(36), ForeignKey("projects.id"), nullable=False, index=True),
    Column("account_id", String(36), ForeignKey("accounts.id"), nullable=True),
    Column("video_uri", Text, nullable=True),
    Column("scheduled_at", DateTime, nullable=True),
    Column("status", String(32), nullable=False),
    Column("created_at", DateTime, nullable=False),
)
Table(
    "metrics",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("project_id", String(36), ForeignKey("projects.id"), nullable=False, index=True),
    Column("metric_name", String(120), nullable=False),
    Column("metric_value", Float, nullable=False),
    Column("dimensions", JSON, nullable=False),
    Column("recorded_at", DateTime, nullable=False),
)


def upgrade() -> None:
    metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    metadata.drop_all(bind=op.get_bind())
