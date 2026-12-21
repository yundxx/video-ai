"""M0 tenancy, RLS, budget guard, immutable ledger and outbox

Revision ID: 0002_m0_tenancy_budget
Revises: 0001_initial
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_m0_tenancy_budget"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "tenants",
    "memberships",
    "refresh_tokens",
    "invitations",
    "price_rates",
    "video_budgets",
    "budget_holds",
    "cost_ledger_entries",
    "outbox_events",
)


def _index(name: str, table: str, columns: list[str], unique: bool = False) -> None:
    op.create_index(name, table, columns, unique=unique)


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    # Upgrade the original global users table into an identity table, preserving any legacy rows.
    op.add_column("users", sa.Column("password_hash", sa.String(255), nullable=True))
    op.add_column("users", sa.Column("is_active", sa.Boolean(), nullable=True))
    op.add_column("users", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))
    op.execute(
        "UPDATE users SET password_hash = 'disabled$0$AA$AA', "
        "is_active = TRUE, updated_at = CURRENT_TIMESTAMP "
        "WHERE password_hash IS NULL"
    )
    if dialect == "postgresql":
        op.alter_column("users", "email", existing_type=sa.String(255), type_=sa.String(320), nullable=False)
        op.alter_column("users", "password_hash", existing_type=sa.String(255), nullable=False)
        op.alter_column("users", "is_active", existing_type=sa.Boolean(), nullable=False)
        op.alter_column("users", "updated_at", existing_type=sa.DateTime(timezone=True), nullable=False)
    elif dialect == "sqlite":
        with op.batch_alter_table("users", recreate="always") as batch:
            batch.alter_column("email", existing_type=sa.String(255), type_=sa.String(320), nullable=False)
            batch.alter_column("password_hash", existing_type=sa.String(255), nullable=False)
            batch.alter_column("is_active", existing_type=sa.Boolean(), nullable=False)
            batch.alter_column("updated_at", existing_type=sa.DateTime(timezone=True), nullable=False)

    op.create_table(
        "tenants",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column("default_video_limit_fen", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("slug", name="uq_tenants_slug"),
        sa.CheckConstraint(
            "default_video_limit_fen >= 0 AND default_video_limit_fen <= 1000",
            name="ck_tenants_default_video_limit",
        ),
    )
    _index("ix_tenants_slug", "tenants", ["slug"], unique=True)

    op.create_table(
        "memberships",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "user_id", name="uq_memberships_tenant_user"),
        sa.CheckConstraint(
            "role IN ('owner','admin','reviewer','creator','operator')",
            name="ck_memberships_role",
        ),
        sa.CheckConstraint("status IN ('active','disabled')", name="ck_memberships_status"),
    )
    _index("ix_memberships_tenant_id", "memberships", ["tenant_id"])
    _index("ix_memberships_user_id", "memberships", ["user_id"])

    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("membership_id", sa.String(36), sa.ForeignKey("memberships.id"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replaced_by_id", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("token_hash", name="uq_refresh_tokens_token_hash"),
    )
    _index("ix_refresh_tokens_tenant_id", "refresh_tokens", ["tenant_id"])
    _index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])
    _index("ix_refresh_tokens_membership_id", "refresh_tokens", ["membership_id"])

    op.create_table(
        "invitations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("invited_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("token_hash", name="uq_invitations_token_hash"),
        sa.CheckConstraint(
            "role IN ('admin','reviewer','creator','operator')",
            name="ck_invitations_role",
        ),
    )
    _index("ix_invitations_tenant_id", "invitations", ["tenant_id"])
    _index("ix_invitations_email", "invitations", ["email"])

    op.create_table(
        "price_rates",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("provider", sa.String(80), nullable=False),
        sa.Column("model", sa.String(160), nullable=False),
        sa.Column("capability", sa.String(80), nullable=False),
        sa.Column("unit", sa.String(32), nullable=False),
        sa.Column("pricing_variant", sa.String(160), nullable=False),
        sa.Column("unit_price_micros_fen", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(8), nullable=False),
        sa.Column("tax_mode", sa.String(32), nullable=False),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("max_units", sa.Integer(), nullable=True),
        sa.Column("source_url", sa.String(1000), nullable=False),
        sa.Column("source_verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("pricing_version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("unit_price_micros_fen > 0", name="ck_price_rates_positive_price"),
        sa.CheckConstraint("currency = 'CNY'", name="ck_price_rates_currency_cny"),
        sa.CheckConstraint("status IN ('active','retired')", name="ck_price_rates_status"),
        sa.CheckConstraint(
            "effective_to IS NULL OR effective_to > effective_from", name="ck_price_rates_window"
        ),
        sa.CheckConstraint("max_units IS NULL OR max_units > 0", name="ck_price_rates_max_units"),
        sa.UniqueConstraint(
            "tenant_id",
            "provider",
            "model",
            "capability",
            "unit",
            "pricing_variant",
            "pricing_version",
            name="uq_price_rates_version",
        ),
    )
    _index("ix_price_rates_tenant_id", "price_rates", ["tenant_id"])

    op.create_table(
        "video_budgets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("video_id", sa.String(64), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("limit_fen", sa.Integer(), nullable=False),
        sa.Column("spent_fen", sa.Integer(), nullable=False),
        sa.Column("reserved_fen", sa.Integer(), nullable=False),
        sa.Column("uncertain_fen", sa.Integer(), nullable=False),
        sa.Column("overage_fen", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(8), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("billing_exception", sa.Boolean(), nullable=False),
        sa.Column("billing_exception_reason", sa.String(500), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "video_id", name="uq_video_budgets_tenant_video"),
        sa.CheckConstraint("limit_fen >= 0 AND limit_fen <= 1000", name="ck_video_budgets_hard_cap"),
        sa.CheckConstraint(
            "spent_fen >= 0 AND reserved_fen >= 0 AND uncertain_fen >= 0 AND overage_fen >= 0",
            name="ck_video_budgets_nonnegative",
        ),
        sa.CheckConstraint(
            "spent_fen + reserved_fen + uncertain_fen <= limit_fen",
            name="ck_video_budgets_counter_invariant",
        ),
        sa.CheckConstraint("currency = 'CNY'", name="ck_video_budgets_currency_cny"),
        sa.CheckConstraint(
            "status IN ('active','budget_blocked','exhausted','closed')",
            name="ck_video_budgets_status",
        ),
        sa.CheckConstraint("version >= 0", name="ck_video_budgets_version"),
    )
    _index("ix_video_budgets_tenant_id", "video_budgets", ["tenant_id"])
    _index("ix_video_budgets_video_id", "video_budgets", ["video_id"])
    _index("ix_video_budgets_created_by", "video_budgets", ["created_by"])

    op.create_table(
        "budget_holds",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("budget_id", sa.String(36), sa.ForeignKey("video_budgets.id"), nullable=False),
        sa.Column("workflow_run_id", sa.String(64), nullable=True),
        sa.Column("stage_key", sa.String(16), nullable=False),
        sa.Column("task_id", sa.String(64), nullable=True),
        sa.Column("attempt_no", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(160), nullable=False),
        sa.Column("request_fingerprint", sa.String(64), nullable=False),
        sa.Column("provider", sa.String(80), nullable=False),
        sa.Column("model", sa.String(160), nullable=False),
        sa.Column("capability", sa.String(80), nullable=False),
        sa.Column("unit", sa.String(32), nullable=False),
        sa.Column("pricing_variant", sa.String(160), nullable=False),
        sa.Column("metric_kind", sa.String(32), nullable=False),
        sa.Column("max_units", sa.Integer(), nullable=False),
        sa.Column("rate_id", sa.String(36), sa.ForeignKey("price_rates.id"), nullable=False),
        sa.Column("unit_price_micros_fen", sa.BigInteger(), nullable=False),
        sa.Column("pricing_version", sa.Integer(), nullable=False),
        sa.Column("pricing_snapshot", sa.JSON(), nullable=False),
        sa.Column("reserved_fen", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("provider_receipt_ref", sa.String(255), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "idempotency_key", name="uq_budget_holds_idempotency"),
        sa.CheckConstraint("reserved_fen > 0", name="ck_budget_holds_positive_reservation"),
        sa.CheckConstraint("max_units > 0", name="ck_budget_holds_positive_units"),
        sa.CheckConstraint("attempt_no >= 1", name="ck_budget_holds_attempt"),
        sa.CheckConstraint(
            "status IN ('held','settling','uncertain','settled','released','exception')",
            name="ck_budget_holds_status",
        ),
    )
    _index("ix_budget_holds_tenant_id", "budget_holds", ["tenant_id"])
    _index("ix_budget_holds_budget_id", "budget_holds", ["budget_id"])

    op.create_table(
        "cost_ledger_entries",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("budget_id", sa.String(36), sa.ForeignKey("video_budgets.id"), nullable=False),
        sa.Column("hold_id", sa.String(36), sa.ForeignKey("budget_holds.id"), nullable=True),
        sa.Column("video_id", sa.String(64), nullable=False),
        sa.Column("workflow_run_id", sa.String(64), nullable=True),
        sa.Column("task_id", sa.String(64), nullable=True),
        sa.Column("stage_key", sa.String(16), nullable=False),
        sa.Column("attempt_no", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(80), nullable=False),
        sa.Column("model", sa.String(160), nullable=False),
        sa.Column("metric_kind", sa.String(32), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.BigInteger(), nullable=False),
        sa.Column("pricing_version", sa.Integer(), nullable=False),
        sa.Column("estimated_fen", sa.Integer(), nullable=False),
        sa.Column("actual_fen", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(8), nullable=False),
        sa.Column("billable", sa.Boolean(), nullable=False),
        sa.Column("provider_receipt_id", sa.String(255), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("entry_kind", sa.String(24), nullable=False),
        sa.CheckConstraint(
            "entry_kind IN ('charge','release','adjustment','error')", name="ck_cost_ledger_kind"
        ),
        sa.CheckConstraint(
            "estimated_fen >= 0 AND actual_fen >= 0", name="ck_cost_ledger_nonnegative"
        ),
        sa.CheckConstraint("quantity >= 0", name="ck_cost_ledger_quantity"),
        sa.CheckConstraint("currency = 'CNY'", name="ck_cost_ledger_currency_cny"),
    )
    _index("ix_cost_ledger_entries_tenant_id", "cost_ledger_entries", ["tenant_id"])
    _index("ix_cost_ledger_entries_budget_id", "cost_ledger_entries", ["budget_id"])
    _index("ix_cost_ledger_entries_hold_id", "cost_ledger_entries", ["hold_id"])
    _index("ix_cost_ledger_entries_video_id", "cost_ledger_entries", ["video_id"])

    op.create_table(
        "outbox_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("aggregate_type", sa.String(80), nullable=False),
        sa.Column("aggregate_id", sa.String(64), nullable=False),
        sa.Column("aggregate_version", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(120), nullable=False),
        sa.Column("correlation_id", sa.String(64), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.String(255), nullable=True),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("attempts >= 0", name="ck_outbox_attempts"),
        sa.CheckConstraint("schema_version >= 1", name="ck_outbox_schema_version"),
    )
    _index("ix_outbox_events_tenant_id", "outbox_events", ["tenant_id"])
    _index("ix_outbox_events_aggregate_id", "outbox_events", ["aggregate_id"])

    if dialect != "postgresql":
        return

    tenant_expr = "tenant_id::text = NULLIF(current_setting('app.tenant_id', true), '')"
    user_expr = "user_id::text = NULLIF(current_setting('app.user_id', true), '')"
    op.execute("ALTER TABLE tenants ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE tenants FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenants_select ON tenants FOR SELECT USING ("
        "id::text = NULLIF(current_setting('app.tenant_id', true), '') OR EXISTS ("
        "SELECT 1 FROM memberships m WHERE m.tenant_id = tenants.id "
        "AND m.user_id::text = NULLIF(current_setting('app.user_id', true), '') "
        "AND m.status = 'active'))"
    )
    op.execute(
        "CREATE POLICY tenants_insert ON tenants FOR INSERT WITH CHECK ("
        "id::text = NULLIF(current_setting('app.tenant_id', true), ''))"
    )
    op.execute(
        "CREATE POLICY tenants_update ON tenants FOR UPDATE USING ("
        "id::text = NULLIF(current_setting('app.tenant_id', true), '')) WITH CHECK ("
        "id::text = NULLIF(current_setting('app.tenant_id', true), ''))"
    )
    op.execute(
        "CREATE POLICY tenants_delete ON tenants FOR DELETE USING ("
        "id::text = NULLIF(current_setting('app.tenant_id', true), ''))"
    )

    op.execute("ALTER TABLE memberships ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE memberships FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY memberships_select ON memberships FOR SELECT USING ({tenant_expr} OR {user_expr})"
    )
    op.execute(
        f"CREATE POLICY memberships_write ON memberships FOR ALL USING ({tenant_expr}) WITH CHECK ({tenant_expr})"
    )

    for table in TENANT_TABLES:
        if table in {"tenants", "memberships"}:
            continue
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} FOR ALL USING ({tenant_expr}) WITH CHECK ({tenant_expr})"
        )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION resolve_invitation_tenant(token_hash_input text)
        RETURNS uuid
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
          SELECT tenant_id::uuid
          FROM public.invitations
          WHERE token_hash = token_hash_input
            AND accepted_at IS NULL
            AND revoked_at IS NULL
            AND expires_at > now()
          LIMIT 1
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION resolve_invitation_tenant(text) FROM PUBLIC"
    )
    op.execute(
        "DO $$ BEGIN "
        "IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cloudcut_app') THEN "
        "GRANT EXECUTE ON FUNCTION resolve_invitation_tenant(text) TO cloudcut_app; "
        "REVOKE CREATE ON SCHEMA public FROM PUBLIC; "
        "GRANT USAGE ON SCHEMA public TO cloudcut_app; "
        "GRANT SELECT, INSERT, UPDATE ON users TO cloudcut_app; "
        "GRANT SELECT, INSERT, UPDATE, DELETE ON tenants, memberships, refresh_tokens, invitations, "
        "price_rates, video_budgets, budget_holds, outbox_events TO cloudcut_app; "
        "GRANT SELECT, INSERT ON cost_ledger_entries TO cloudcut_app; "
        "-- Legacy 18-table scaffold remains available only as a deprecated global compatibility API "
        "-- until M1/M2 migrate each surface to tenant-scoped ownership.\n"
        "GRANT SELECT, INSERT, UPDATE, DELETE ON projects, videos, analyses, assets, video_assets, "
        "scripts, renders, authorizations, workflows, tasks, reviews, accounts, execution_nodes, "
        "task_logs, cost_records, publish_jobs, metrics TO cloudcut_app; "
        "END IF; END $$;"
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION reject_cost_ledger_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
          RAISE EXCEPTION 'cost_ledger_entries is append-only' USING ERRCODE = '55000';
        END;
        $$;
        """
    )
    op.execute(
        "CREATE TRIGGER cost_ledger_append_only BEFORE UPDATE OR DELETE ON cost_ledger_entries "
        "FOR EACH ROW EXECUTE FUNCTION reject_cost_ledger_mutation()"
    )


def downgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name
    if dialect == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS cost_ledger_append_only ON cost_ledger_entries")
        op.execute("DROP FUNCTION IF EXISTS reject_cost_ledger_mutation()")
        op.execute("DROP FUNCTION IF EXISTS resolve_invitation_tenant(text)")

    for table in (
        "outbox_events",
        "cost_ledger_entries",
        "budget_holds",
        "video_budgets",
        "price_rates",
        "invitations",
        "refresh_tokens",
        "memberships",
        "tenants",
    ):
        op.drop_table(table)

    if dialect == "sqlite":
        with op.batch_alter_table("users", recreate="always") as batch:
            batch.drop_column("updated_at")
            batch.drop_column("is_active")
            batch.drop_column("password_hash")
            batch.alter_column("email", existing_type=sa.String(320), type_=sa.String(255), nullable=False)
    else:
        op.drop_column("users", "updated_at")
        op.drop_column("users", "is_active")
        op.drop_column("users", "password_hash")
        if dialect == "postgresql":
            op.alter_column("users", "email", existing_type=sa.String(320), type_=sa.String(255), nullable=False)
