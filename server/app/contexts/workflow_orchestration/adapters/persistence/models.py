from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow
from app.shared_kernel.ids import new_id


class WorkflowDefinitionModel(Base):
    __tablename__ = "workflow_definitions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "name", "version", name="uq_workflow_definitions_version"),
        CheckConstraint("status IN ('draft','published','archived')", name="ck_workflow_definitions_status"),
        CheckConstraint("version >= 1", name="ck_workflow_definitions_version_no"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="draft", nullable=False)
    definition: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    published_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class WorkflowRunModel(Base):
    __tablename__ = "workflow_runs"
    __table_args__ = (
        CheckConstraint("status IN ('queued','running','waiting_review','succeeded','failed','cancelled','blocked')", name="ck_workflow_runs_status"),
        CheckConstraint("version >= 1", name="ck_workflow_runs_version"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True, nullable=False)
    project_id: Mapped[str] = mapped_column(ForeignKey("workspace_projects.id"), index=True, nullable=False)
    video_id: Mapped[str] = mapped_column(ForeignKey("workspace_videos.id"), index=True, nullable=False)
    definition_id: Mapped[str] = mapped_column(ForeignKey("workflow_definitions.id"), nullable=False)
    definition_version: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    input_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="queued", nullable=False)
    current_revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class WorkflowRevisionModel(Base):
    __tablename__ = "workflow_revisions"
    __table_args__ = (UniqueConstraint("run_id", "revision_number", name="uq_workflow_revisions_number"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True, nullable=False)
    run_id: Mapped[str] = mapped_column(ForeignKey("workflow_runs.id"), index=True, nullable=False)
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    parent_revision_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    trigger_type: Mapped[str] = mapped_column(String(24), nullable=False)
    trigger_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    input_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class StageTaskModel(Base):
    __tablename__ = "stage_tasks"
    __table_args__ = (
        UniqueConstraint("run_id", "revision_id", "node_key", name="uq_stage_tasks_node_revision"),
        CheckConstraint("attempt >= 0", name="ck_stage_tasks_attempt"),
        CheckConstraint("max_attempts >= 1 AND max_attempts <= 20", name="ck_stage_tasks_max_attempts"),
        CheckConstraint("input_revision >= 1", name="ck_stage_tasks_input_revision"),
        CheckConstraint("status IN ('pending','queued','running','waiting_review','succeeded','failed','cancelled','skipped','blocked')", name="ck_stage_tasks_status"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True, nullable=False)
    run_id: Mapped[str] = mapped_column(ForeignKey("workflow_runs.id"), index=True, nullable=False)
    revision_id: Mapped[str] = mapped_column(ForeignKey("workflow_revisions.id"), index=True, nullable=False)
    node_key: Mapped[str] = mapped_column(String(100), nullable=False)
    stage_code: Mapped[str] = mapped_column(String(16), nullable=False)
    stage_name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    input_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    input_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    output_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    lease_owner: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    lease_token: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    lease_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    error_code: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class StageAttemptModel(Base):
    __tablename__ = "stage_attempts"
    __table_args__ = (UniqueConstraint("task_id", "attempt_no", name="uq_stage_attempts_number"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True, nullable=False)
    task_id: Mapped[str] = mapped_column(ForeignKey("stage_tasks.id"), index=True, nullable=False)
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    worker_id: Mapped[str] = mapped_column(String(160), nullable=False)
    lease_token: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    output_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    billable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    amount_fen: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    budget_hold_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)


class WorkflowArtifactModel(Base):
    __tablename__ = "workflow_artifacts"
    __table_args__ = (
        CheckConstraint("size_bytes > 0", name="ck_workflow_artifacts_size"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True, nullable=False)
    run_id: Mapped[str] = mapped_column(ForeignKey("workflow_runs.id"), index=True, nullable=False)
    revision_id: Mapped[str] = mapped_column(ForeignKey("workflow_revisions.id"), index=True, nullable=False)
    task_id: Mapped[str] = mapped_column(ForeignKey("stage_tasks.id"), index=True, nullable=False)
    attempt_id: Mapped[Optional[str]] = mapped_column(ForeignKey("stage_attempts.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    object_key: Mapped[str] = mapped_column(String(500), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ReviewDecisionModel(Base):
    __tablename__ = "review_decisions"
    __table_args__ = (CheckConstraint("decision IN ('approved','rejected')", name="ck_review_decisions_value"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True, nullable=False)
    run_id: Mapped[str] = mapped_column(ForeignKey("workflow_runs.id"), index=True, nullable=False)
    task_id: Mapped[str] = mapped_column(ForeignKey("stage_tasks.id"), index=True, nullable=False)
    artifact_id: Mapped[Optional[str]] = mapped_column(ForeignKey("workflow_artifacts.id"), nullable=True)
    revision_id: Mapped[str] = mapped_column(ForeignKey("workflow_revisions.id"), nullable=False)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    decided_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class PublishPlanModel(Base):
    __tablename__ = "publish_plans"
    __table_args__ = (CheckConstraint("status IN ('draft','scheduled','ready','confirmed','succeeded','failed','unknown','cancelled')", name="ck_publish_plans_status"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True, nullable=False)
    run_id: Mapped[str] = mapped_column(ForeignKey("workflow_runs.id"), index=True, nullable=False)
    video_id: Mapped[str] = mapped_column(ForeignKey("workspace_videos.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    platform: Mapped[str] = mapped_column(String(40), default="dry_run", nullable=False)
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    updated_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class PublishPackageModel(Base):
    __tablename__ = "publish_packages"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True, nullable=False)
    plan_id: Mapped[str] = mapped_column(ForeignKey("publish_plans.id"), index=True, nullable=False)
    run_id: Mapped[str] = mapped_column(ForeignKey("workflow_runs.id"), nullable=False)
    artifact_id: Mapped[str] = mapped_column(ForeignKey("workflow_artifacts.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    platform: Mapped[str] = mapped_column(String(40), nullable=False)
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    manifest_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    package_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class PublishReceiptModel(Base):
    __tablename__ = "publish_receipts"
    __table_args__ = (
        CheckConstraint("outcome IN ('succeeded','failed','unknown')", name="ck_publish_receipts_outcome"),
        UniqueConstraint("package_id", "attempt_no", name="uq_publish_receipts_attempt"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True, nullable=False)
    plan_id: Mapped[str] = mapped_column(ForeignKey("publish_plans.id"), index=True, nullable=False)
    package_id: Mapped[str] = mapped_column(ForeignKey("publish_packages.id"), index=True, nullable=False)
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)
    receipt_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ZeroCostAuthorizationModel(Base):
    __tablename__ = "workflow_zero_cost_holds"
    __table_args__ = (
        UniqueConstraint("task_id", "attempt_no", name="uq_workflow_zero_cost_attempt"),
        CheckConstraint("amount_fen = 0", name="ck_workflow_zero_cost_amount"),
        CheckConstraint("status IN ('authorized','settled','released','blocked')", name="ck_workflow_zero_cost_status"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True, nullable=False)
    budget_id: Mapped[str] = mapped_column(ForeignKey("video_budgets.id"), index=True, nullable=False)
    run_id: Mapped[str] = mapped_column(ForeignKey("workflow_runs.id"), index=True, nullable=False)
    task_id: Mapped[str] = mapped_column(ForeignKey("stage_tasks.id"), nullable=False)
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    stage_key: Mapped[str] = mapped_column(String(16), nullable=False)
    provider: Mapped[str] = mapped_column(String(80), nullable=False)
    model: Mapped[str] = mapped_column(String(160), nullable=False)
    amount_fen: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
