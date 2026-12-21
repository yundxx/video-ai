"""M1.1 immutable asset versions, version-bound grants and video sources

Revision ID: 0004_m1_1_asset_versions_sources
Revises: 0003_m1_workspace_rights
"""
from __future__ import annotations

import json
import uuid

import sqlalchemy as sa
from alembic import op

revision = "0004_m1_1_asset_versions_sources"
down_revision = "0003_m1_workspace_rights"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    op.create_table(
        "workspace_asset_versions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("asset_id", sa.String(36), sa.ForeignKey("workspace_assets.id"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("media_type", sa.String(120), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("object_key", sa.String(500), nullable=False),
        sa.Column("media_metadata", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version_number >= 1", name="ck_workspace_asset_versions_number"),
        sa.CheckConstraint("kind IN ('video','audio','image')", name="ck_workspace_asset_versions_kind"),
        sa.CheckConstraint("size_bytes > 0", name="ck_workspace_asset_versions_size"),
        sa.UniqueConstraint("asset_id", "version_number", name="uq_workspace_asset_versions_number"),
    )
    op.create_index("ix_workspace_asset_versions_tenant_id", "workspace_asset_versions", ["tenant_id"])
    op.create_index("ix_workspace_asset_versions_asset_id", "workspace_asset_versions", ["asset_id"])
    op.create_index("ix_workspace_asset_versions_sha256", "workspace_asset_versions", ["sha256"])
    op.create_index("ix_workspace_asset_versions_created_by", "workspace_asset_versions", ["created_by"])

    op.add_column("workspace_assets", sa.Column("current_version_id", sa.String(36), nullable=True))
    op.create_index("ix_workspace_assets_current_version_id", "workspace_assets", ["current_version_id"])

    assets = sa.Table("workspace_assets", sa.MetaData(), autoload_with=bind)
    versions = sa.table(
        "workspace_asset_versions",
        sa.column("id", sa.String),
        sa.column("tenant_id", sa.String),
        sa.column("asset_id", sa.String),
        sa.column("version_number", sa.Integer),
        sa.column("name", sa.String),
        sa.column("original_filename", sa.String),
        sa.column("media_type", sa.String),
        sa.column("kind", sa.String),
        sa.column("size_bytes", sa.BigInteger),
        sa.column("sha256", sa.String),
        sa.column("object_key", sa.String),
        sa.column("media_metadata", sa.JSON),
        sa.column("created_by", sa.String),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    version_one: dict[str, str] = {}
    rows = bind.execute(
        sa.select(
            assets.c.id, assets.c.tenant_id, assets.c.name, assets.c.original_filename,
            assets.c.media_type, assets.c.kind, assets.c.size_bytes, assets.c.sha256,
            assets.c.object_key, assets.c.media_metadata, assets.c.created_by, assets.c.created_at,
        )
    ).mappings().all()
    for row in rows:
        version_id = str(uuid.uuid4())
        version_one[row["id"]] = version_id
        metadata = row["media_metadata"]
        if isinstance(metadata, str):
            metadata = json.loads(metadata)
        bind.execute(
            versions.insert().values(
                id=version_id, tenant_id=row["tenant_id"], asset_id=row["id"], version_number=1,
                name=row["name"], original_filename=row["original_filename"],
                media_type=row["media_type"], kind=row["kind"], size_bytes=row["size_bytes"],
                sha256=row["sha256"], object_key=row["object_key"], media_metadata=metadata or {},
                created_by=row["created_by"], created_at=row["created_at"],
            )
        )
        bind.execute(
            sa.text("UPDATE workspace_assets SET current_version_id=:version_id WHERE id=:asset_id"),
            {"version_id": version_id, "asset_id": row["id"]},
        )

    op.add_column("authorization_grants", sa.Column("asset_version_id", sa.String(36), nullable=True))
    op.create_index("ix_authorization_grants_asset_version_id", "authorization_grants", ["asset_version_id"])
    grant_rows = bind.execute(sa.text("SELECT id, asset_id, asset_version_id FROM authorization_grants")).mappings().all()
    for row in grant_rows:
        version_id = row["asset_version_id"] or version_one.get(row["asset_id"])
        if version_id is not None:
            bind.execute(
                sa.text("UPDATE authorization_grants SET asset_version_id=:version_id WHERE id=:grant_id"),
                {"version_id": version_id, "grant_id": row["id"]},
            )
    with op.batch_alter_table("authorization_grants") as batch_op:
        batch_op.alter_column("asset_version_id", existing_type=sa.String(36), nullable=False)
        batch_op.create_foreign_key(
            "fk_authorization_grants_asset_version", "workspace_asset_versions",
            ["asset_version_id"], ["id"],
        )

    op.create_table(
        "video_sources",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("video_id", sa.String(36), sa.ForeignKey("workspace_videos.id"), nullable=False),
        sa.Column("asset_id", sa.String(36), sa.ForeignKey("workspace_assets.id"), nullable=False),
        sa.Column("asset_version_id", sa.String(36), sa.ForeignKey("workspace_asset_versions.id"), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('visual','voiceover','music','reference')", name="ck_video_sources_role"),
        sa.CheckConstraint("sort_order >= 0", name="ck_video_sources_sort"),
        sa.UniqueConstraint(
            "video_id", "asset_id", "asset_version_id", "role",
            name="uq_video_sources_video_asset_version_role",
        ),
    )
    op.create_index("ix_video_sources_tenant_id", "video_sources", ["tenant_id"])
    op.create_index("ix_video_sources_video_id", "video_sources", ["video_id"])
    op.create_index("ix_video_sources_asset_id", "video_sources", ["asset_id"])
    op.create_index("ix_video_sources_asset_version_id", "video_sources", ["asset_version_id"])

    if bind.dialect.name != "postgresql":
        return
    tenant_expr = "tenant_id::text = NULLIF(current_setting('app.tenant_id', true), '')"
    for table in ("workspace_asset_versions", "video_sources"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} FOR ALL USING ({tenant_expr}) WITH CHECK ({tenant_expr})"
        )
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='cloudcut_app') THEN "
        "GRANT SELECT, INSERT ON workspace_asset_versions TO cloudcut_app; "
        "GRANT SELECT, INSERT, UPDATE, DELETE ON video_sources TO cloudcut_app; "
        "END IF; END $$;"
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION reject_asset_version_mutation()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          RAISE EXCEPTION 'workspace_asset_versions is immutable' USING ERRCODE = '55000';
        END; $$;
        """
    )
    op.execute(
        "CREATE TRIGGER workspace_asset_versions_immutable BEFORE UPDATE OR DELETE ON workspace_asset_versions "
        "FOR EACH ROW EXECUTE FUNCTION reject_asset_version_mutation()"
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS workspace_asset_versions_immutable ON workspace_asset_versions")
        op.execute("DROP FUNCTION IF EXISTS reject_asset_version_mutation()")
    op.drop_table("video_sources")
    op.drop_index("ix_authorization_grants_asset_version_id", table_name="authorization_grants")
    with op.batch_alter_table("authorization_grants") as batch_op:
        batch_op.drop_constraint("fk_authorization_grants_asset_version", type_="foreignkey")
        batch_op.drop_column("asset_version_id")
    op.drop_index("ix_workspace_assets_current_version_id", table_name="workspace_assets")
    with op.batch_alter_table("workspace_assets") as batch_op:
        batch_op.drop_column("current_version_id")
    op.drop_table("workspace_asset_versions")
