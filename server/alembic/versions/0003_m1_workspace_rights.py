"""M1 tenant projects, videos, local assets, authorization grants and audit events

Revision ID: 0003_m1_workspace_rights
Revises: 0002_m0_tenancy_budget
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_m1_workspace_rights"
down_revision = "0002_m0_tenancy_budget"
branch_labels = None
depends_on = None

M1_TABLES = (
    "workspace_projects",
    "workspace_videos",
    "workspace_assets",
    "authorization_grants",
    "authorization_grant_events",
)


def upgrade() -> None:
    op.create_table(
        "workspace_projects",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("updated_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("archived_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("status IN ('active','archived')", name="ck_workspace_projects_status"),
        sa.CheckConstraint("version >= 0", name="ck_workspace_projects_version"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_workspace_projects_tenant_id"),
    )
    op.create_index("ix_workspace_projects_tenant_id", "workspace_projects", ["tenant_id"])
    op.create_index("ix_workspace_projects_created_by", "workspace_projects", ["created_by"])

    op.create_table(
        "workspace_videos",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("workspace_projects.id"), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("target_duration_seconds", sa.Integer(), nullable=True),
        sa.Column("aspect_ratio", sa.String(8), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("archived_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("status IN ('active','archived')", name="ck_workspace_videos_status"),
        sa.CheckConstraint("version >= 0", name="ck_workspace_videos_version"),
        sa.CheckConstraint(
            "target_duration_seconds IS NULL OR (target_duration_seconds >= 1 AND target_duration_seconds <= 3600)",
            name="ck_workspace_videos_duration",
        ),
        sa.CheckConstraint("aspect_ratio IN ('9:16','16:9','1:1')", name="ck_workspace_videos_aspect"),
    )
    op.create_index("ix_workspace_videos_tenant_id", "workspace_videos", ["tenant_id"])
    op.create_index("ix_workspace_videos_project_id", "workspace_videos", ["project_id"])
    op.create_index("ix_workspace_videos_created_by", "workspace_videos", ["created_by"])

    op.create_table(
        "workspace_assets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("workspace_projects.id"), nullable=False),
        sa.Column("video_id", sa.String(36), nullable=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("media_type", sa.String(120), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("object_key", sa.String(500), nullable=False),
        sa.Column("media_metadata", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("archived_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("status IN ('active','archived')", name="ck_workspace_assets_status"),
        sa.CheckConstraint("kind IN ('video','audio','image')", name="ck_workspace_assets_kind"),
        sa.CheckConstraint("size_bytes > 0", name="ck_workspace_assets_size"),
        sa.CheckConstraint("version >= 0", name="ck_workspace_assets_version"),
    )
    op.create_index("ix_workspace_assets_tenant_id", "workspace_assets", ["tenant_id"])
    op.create_index("ix_workspace_assets_project_id", "workspace_assets", ["project_id"])
    op.create_index("ix_workspace_assets_video_id", "workspace_assets", ["video_id"])
    op.create_index("ix_workspace_assets_sha256", "workspace_assets", ["sha256"])
    op.create_index("ix_workspace_assets_created_by", "workspace_assets", ["created_by"])

    op.create_table(
        "authorization_grants",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("asset_id", sa.String(36), sa.ForeignKey("workspace_assets.id"), nullable=False),
        sa.Column("subject_type", sa.String(16), nullable=False),
        sa.Column("subject_name", sa.String(160), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("evidence_ref", sa.String(500), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("granted_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("revoked_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoke_reason", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('active','revoked')", name="ck_authorization_grants_status"),
        sa.CheckConstraint(
            "subject_type IN ('person','voice','asset','other')",
            name="ck_authorization_grants_subject_type",
        ),
        sa.CheckConstraint(
            "valid_until IS NULL OR valid_until > valid_from", name="ck_authorization_grants_window"
        ),
    )
    op.create_index("ix_authorization_grants_tenant_id", "authorization_grants", ["tenant_id"])
    op.create_index("ix_authorization_grants_asset_id", "authorization_grants", ["asset_id"])

    op.create_table(
        "authorization_grant_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("grant_id", sa.String(36), sa.ForeignKey("authorization_grants.id"), nullable=False),
        sa.Column("event_type", sa.String(16), nullable=False),
        sa.Column("actor_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.CheckConstraint("event_type IN ('granted','revoked')", name="ck_authorization_events_type"),
    )
    op.create_index("ix_authorization_grant_events_tenant_id", "authorization_grant_events", ["tenant_id"])
    op.create_index("ix_authorization_grant_events_grant_id", "authorization_grant_events", ["grant_id"])

    if op.get_bind().dialect.name != "postgresql":
        return
    tenant_expr = "tenant_id::text = NULLIF(current_setting('app.tenant_id', true), '')"
    for table in M1_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} FOR ALL USING ({tenant_expr}) WITH CHECK ({tenant_expr})"
        )
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='cloudcut_app') THEN "
        "GRANT SELECT, INSERT, UPDATE, DELETE ON workspace_projects, workspace_videos, workspace_assets, "
        "authorization_grants TO cloudcut_app; "
        "GRANT SELECT, INSERT ON authorization_grant_events TO cloudcut_app; "
        "END IF; END $$;"
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION reject_authorization_event_mutation()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          RAISE EXCEPTION 'authorization_grant_events is append-only' USING ERRCODE = '55000';
        END; $$;
        """
    )
    op.execute(
        "CREATE TRIGGER authorization_events_append_only BEFORE UPDATE OR DELETE ON authorization_grant_events "
        "FOR EACH ROW EXECUTE FUNCTION reject_authorization_event_mutation()"
    )


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            "DROP TRIGGER IF EXISTS authorization_events_append_only ON authorization_grant_events"
        )
        op.execute("DROP FUNCTION IF EXISTS reject_authorization_event_mutation()")
    for table in reversed(M1_TABLES):
        op.drop_table(table)
