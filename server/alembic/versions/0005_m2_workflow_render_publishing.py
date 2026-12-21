"""M2 workflow definitions, runs, tasks, artifacts, reviews and dry-run publishing

Revision ID: 0005_m2_workflow
Revises: 0004_m1_1_asset_versions_sources
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005_m2_workflow"
down_revision = "0004_m1_1_asset_versions_sources"
branch_labels = None
depends_on = None

TABLES = (
    "workflow_definitions", "workflow_runs", "workflow_revisions", "stage_tasks", "stage_attempts",
    "workflow_artifacts", "review_decisions", "publish_plans", "publish_packages", "publish_receipts", "workflow_zero_cost_holds",
)
APPEND_ONLY = ("workflow_revisions", "workflow_artifacts", "review_decisions", "publish_packages", "publish_receipts")


def _id_cols():
    return [
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
    ]


def _user_fk(name, nullable=False):
    return sa.Column(name, sa.String(36), sa.ForeignKey("users.id"), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "workflow_definitions", *_id_cols(),
        sa.Column("name", sa.String(120), nullable=False), sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False), sa.Column("definition", sa.JSON(), nullable=False),
        sa.Column("checksum", sa.String(64), nullable=False), _user_fk("created_by"),
        _user_fk("published_by", True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("tenant_id", "name", "version", name="uq_workflow_definitions_version"),
        sa.CheckConstraint("status IN ('draft','published','archived')", name="ck_workflow_definitions_status"),
        sa.CheckConstraint("version >= 1", name="ck_workflow_definitions_version_no"),
    )
    op.create_table(
        "workflow_runs", *_id_cols(),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("workspace_projects.id"), nullable=False),
        sa.Column("video_id", sa.String(36), sa.ForeignKey("workspace_videos.id"), nullable=False),
        sa.Column("definition_id", sa.String(36), sa.ForeignKey("workflow_definitions.id"), nullable=False),
        sa.Column("definition_version", sa.Integer(), nullable=False), sa.Column("title", sa.String(160), nullable=False),
        sa.Column("input_json", sa.JSON(), nullable=False), sa.Column("status", sa.String(24), nullable=False),
        sa.Column("current_revision", sa.Integer(), nullable=False), sa.Column("error_message", sa.Text(), nullable=True),
        _user_fk("created_by"), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True), sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("status IN ('queued','running','waiting_review','succeeded','failed','cancelled','blocked')", name="ck_workflow_runs_status"),
        sa.CheckConstraint("version >= 1", name="ck_workflow_runs_version"),
    )
    op.create_table(
        "workflow_revisions", *_id_cols(),
        sa.Column("run_id", sa.String(36), sa.ForeignKey("workflow_runs.id"), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False), sa.Column("parent_revision_id", sa.String(36), nullable=True),
        sa.Column("trigger_type", sa.String(24), nullable=False), sa.Column("trigger_reason", sa.Text(), nullable=False),
        sa.Column("input_json", sa.JSON(), nullable=False), _user_fk("created_by", True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("run_id", "revision_number", name="uq_workflow_revisions_number"),
    )
    op.create_table(
        "stage_tasks", *_id_cols(),
        sa.Column("run_id", sa.String(36), sa.ForeignKey("workflow_runs.id"), nullable=False),
        sa.Column("revision_id", sa.String(36), sa.ForeignKey("workflow_revisions.id"), nullable=False),
        sa.Column("node_key", sa.String(100), nullable=False), sa.Column("stage_code", sa.String(16), nullable=False),
        sa.Column("stage_name", sa.String(120), nullable=False), sa.Column("status", sa.String(24), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False), sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("input_revision", sa.Integer(), nullable=False), sa.Column("input_json", sa.JSON(), nullable=False),
        sa.Column("output_json", sa.JSON(), nullable=False), sa.Column("idempotency_key", sa.String(160), unique=True, nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False), sa.Column("lease_owner", sa.String(160), nullable=True),
        sa.Column("lease_token", sa.Integer(), nullable=False), sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True), sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True), sa.Column("error_code", sa.String(100), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("run_id", "revision_id", "node_key", name="uq_stage_tasks_node_revision"),
        sa.CheckConstraint("attempt >= 0", name="ck_stage_tasks_attempt"),
        sa.CheckConstraint("max_attempts >= 1 AND max_attempts <= 20", name="ck_stage_tasks_max_attempts"),
        sa.CheckConstraint("input_revision >= 1", name="ck_stage_tasks_input_revision"),
        sa.CheckConstraint("status IN ('pending','queued','running','waiting_review','succeeded','failed','cancelled','skipped','blocked')", name="ck_stage_tasks_status"),
    )
    op.create_table(
        "stage_attempts", *_id_cols(),
        sa.Column("task_id", sa.String(36), sa.ForeignKey("stage_tasks.id"), nullable=False),
        sa.Column("attempt_no", sa.Integer(), nullable=False), sa.Column("worker_id", sa.String(160), nullable=False),
        sa.Column("lease_token", sa.Integer(), nullable=False), sa.Column("status", sa.String(24), nullable=False),
        sa.Column("output_json", sa.JSON(), nullable=False), sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False), sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("billable", sa.Boolean(), nullable=False), sa.Column("amount_fen", sa.Integer(), nullable=False),
        sa.Column("budget_hold_id", sa.String(36), nullable=True),
        sa.UniqueConstraint("task_id", "attempt_no", name="uq_stage_attempts_number"),
    )
    op.create_table(
        "workflow_artifacts", *_id_cols(),
        sa.Column("run_id", sa.String(36), sa.ForeignKey("workflow_runs.id"), nullable=False),
        sa.Column("revision_id", sa.String(36), sa.ForeignKey("workflow_revisions.id"), nullable=False),
        sa.Column("task_id", sa.String(36), sa.ForeignKey("stage_tasks.id"), nullable=False),
        sa.Column("attempt_id", sa.String(36), sa.ForeignKey("stage_attempts.id"), nullable=True),
        sa.Column("kind", sa.String(40), nullable=False), sa.Column("name", sa.String(160), nullable=False),
        sa.Column("mime_type", sa.String(120), nullable=False), sa.Column("object_key", sa.String(500), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False), sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("size_bytes > 0", name="ck_workflow_artifacts_size"),
    )
    op.create_table(
        "review_decisions", *_id_cols(),
        sa.Column("run_id", sa.String(36), sa.ForeignKey("workflow_runs.id"), nullable=False),
        sa.Column("task_id", sa.String(36), sa.ForeignKey("stage_tasks.id"), nullable=False),
        sa.Column("artifact_id", sa.String(36), sa.ForeignKey("workflow_artifacts.id"), nullable=True),
        sa.Column("revision_id", sa.String(36), sa.ForeignKey("workflow_revisions.id"), nullable=False),
        sa.Column("decision", sa.String(16), nullable=False), sa.Column("reason", sa.Text(), nullable=False),
        _user_fk("decided_by"), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("decision IN ('approved','rejected')", name="ck_review_decisions_value"),
    )
    op.create_table(
        "publish_plans", *_id_cols(),
        sa.Column("run_id", sa.String(36), sa.ForeignKey("workflow_runs.id"), nullable=False),
        sa.Column("video_id", sa.String(36), sa.ForeignKey("workspace_videos.id"), nullable=False),
        sa.Column("title", sa.String(160), nullable=False), sa.Column("description", sa.Text(), nullable=False),
        sa.Column("platform", sa.String(40), nullable=False), sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(24), nullable=False), _user_fk("created_by"), _user_fk("updated_by"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("status IN ('draft','scheduled','ready','confirmed','succeeded','failed','unknown','cancelled')", name="ck_publish_plans_status"),
    )
    op.create_table(
        "publish_packages", *_id_cols(),
        sa.Column("plan_id", sa.String(36), sa.ForeignKey("publish_plans.id"), nullable=False),
        sa.Column("run_id", sa.String(36), sa.ForeignKey("workflow_runs.id"), nullable=False),
        sa.Column("artifact_id", sa.String(36), sa.ForeignKey("workflow_artifacts.id"), nullable=False),
        sa.Column("title", sa.String(160), nullable=False), sa.Column("description", sa.Text(), nullable=False),
        sa.Column("platform", sa.String(40), nullable=False), sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("manifest_json", sa.JSON(), nullable=False), sa.Column("package_sha256", sa.String(64), nullable=False),
        _user_fk("created_by"), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "publish_receipts", *_id_cols(),
        sa.Column("plan_id", sa.String(36), sa.ForeignKey("publish_plans.id"), nullable=False),
        sa.Column("package_id", sa.String(36), sa.ForeignKey("publish_packages.id"), nullable=False),
        sa.Column("attempt_no", sa.Integer(), nullable=False), sa.Column("outcome", sa.String(16), nullable=False),
        sa.Column("receipt_json", sa.JSON(), nullable=False), _user_fk("created_by"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("outcome IN ('succeeded','failed','unknown')", name="ck_publish_receipts_outcome"),
        sa.UniqueConstraint("package_id", "attempt_no", name="uq_publish_receipts_attempt"),
    )
    op.create_table(
        "workflow_zero_cost_holds", *_id_cols(),
        sa.Column("budget_id", sa.String(36), sa.ForeignKey("video_budgets.id"), nullable=False),
        sa.Column("run_id", sa.String(36), sa.ForeignKey("workflow_runs.id"), nullable=False),
        sa.Column("task_id", sa.String(36), sa.ForeignKey("stage_tasks.id"), nullable=False),
        sa.Column("attempt_no", sa.Integer(), nullable=False), sa.Column("stage_key", sa.String(16), nullable=False),
        sa.Column("provider", sa.String(80), nullable=False), sa.Column("model", sa.String(160), nullable=False),
        sa.Column("amount_fen", sa.Integer(), nullable=False), sa.Column("status", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(500), nullable=True), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("task_id", "attempt_no", name="uq_workflow_zero_cost_attempt"),
        sa.CheckConstraint("amount_fen = 0", name="ck_workflow_zero_cost_amount"),
        sa.CheckConstraint("status IN ('authorized','settled','released','blocked')", name="ck_workflow_zero_cost_status"),
    )
    for table in TABLES:
        op.create_index(f"ix_{table}_tenant_id", table, ["tenant_id"])
    op.create_index("ix_workflow_runs_video_id", "workflow_runs", ["video_id"])
    op.create_index("ix_stage_tasks_status", "stage_tasks", ["status", "available_at"])
    op.create_index("ix_stage_attempts_task_id", "stage_attempts", ["task_id"])
    op.create_index("ix_workflow_artifacts_run_id", "workflow_artifacts", ["run_id"])
    op.create_index("ix_review_decisions_run_id", "review_decisions", ["run_id"])
    op.create_index("ix_publish_plans_run_id", "publish_plans", ["run_id"])
    op.create_index("ix_publish_packages_plan_id", "publish_packages", ["plan_id"])
    op.create_index("ix_publish_receipts_plan_id", "publish_receipts", ["plan_id"])
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    tenant_expr = "tenant_id::text = NULLIF(current_setting('app.tenant_id', true), '')"
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_isolation ON {table} FOR ALL USING ({tenant_expr}) WITH CHECK ({tenant_expr})")
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='cloudcut_app') THEN "
        "GRANT SELECT, INSERT, UPDATE ON workflow_definitions, workflow_runs, stage_tasks, stage_attempts, publish_plans, workflow_zero_cost_holds TO cloudcut_app; "
        "GRANT SELECT, INSERT ON workflow_revisions, workflow_artifacts, review_decisions, publish_packages, publish_receipts TO cloudcut_app; "
        "END IF; END $$;"
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION reject_m2_append_only_mutation()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          RAISE EXCEPTION 'M2 record is immutable/append-only' USING ERRCODE = '55000';
        END; $$;
        """
    )
    for table in APPEND_ONLY:
        op.execute(f"CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION reject_m2_append_only_mutation()")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in APPEND_ONLY:
            op.execute(f"DROP TRIGGER IF EXISTS {table}_append_only ON {table}")
        op.execute("DROP FUNCTION IF EXISTS reject_m2_append_only_mutation()")
    for table in reversed(TABLES):
        op.drop_table(table)
