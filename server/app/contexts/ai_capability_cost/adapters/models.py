from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow
from app.shared_kernel.ids import new_id


class PriceRateModel(Base):
    __tablename__ = "price_rates"
    __table_args__ = (
        CheckConstraint("unit_price_micros_fen > 0", name="ck_price_rates_positive_price"),
        CheckConstraint("currency = 'CNY'", name="ck_price_rates_currency_cny"),
        CheckConstraint("status IN ('active','retired')", name="ck_price_rates_status"),
        CheckConstraint("effective_to IS NULL OR effective_to > effective_from", name="ck_price_rates_window"),
        CheckConstraint("max_units IS NULL OR max_units > 0", name="ck_price_rates_max_units"),
        UniqueConstraint(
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

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(80), nullable=False)
    model: Mapped[str] = mapped_column(String(160), nullable=False)
    capability: Mapped[str] = mapped_column(String(80), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    pricing_variant: Mapped[str] = mapped_column(String(160), nullable=False, default="default")
    unit_price_micros_fen: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="CNY", nullable=False)
    tax_mode: Mapped[str] = mapped_column(String(32), default="tax_inclusive", nullable=False)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_to: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    max_units: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    source_verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    pricing_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class VideoBudgetModel(Base):
    __tablename__ = "video_budgets"
    __table_args__ = (
        UniqueConstraint("tenant_id", "video_id", name="uq_video_budgets_tenant_video"),
        CheckConstraint("limit_fen >= 0 AND limit_fen <= 1000", name="ck_video_budgets_hard_cap"),
        CheckConstraint(
            "spent_fen >= 0 AND reserved_fen >= 0 AND uncertain_fen >= 0 AND overage_fen >= 0",
            name="ck_video_budgets_nonnegative",
        ),
        CheckConstraint(
            "spent_fen + reserved_fen + uncertain_fen <= limit_fen",
            name="ck_video_budgets_counter_invariant",
        ),
        CheckConstraint("currency = 'CNY'", name="ck_video_budgets_currency_cny"),
        CheckConstraint(
            "status IN ('active','budget_blocked','exhausted','closed')",
            name="ck_video_budgets_status",
        ),
        CheckConstraint("version >= 0", name="ck_video_budgets_version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True, nullable=False)
    video_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    limit_fen: Mapped[int] = mapped_column(Integer, nullable=False)
    spent_fen: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reserved_fen: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    uncertain_fen: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    overage_fen: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="CNY", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)
    billing_exception: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    billing_exception_reason: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class BudgetHoldModel(Base):
    __tablename__ = "budget_holds"
    __table_args__ = (
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_budget_holds_idempotency"),
        CheckConstraint("reserved_fen > 0", name="ck_budget_holds_positive_reservation"),
        CheckConstraint("max_units > 0", name="ck_budget_holds_positive_units"),
        CheckConstraint("attempt_no >= 1", name="ck_budget_holds_attempt"),
        CheckConstraint(
            "status IN ('held','settling','uncertain','settled','released','exception')",
            name="ck_budget_holds_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True, nullable=False)
    budget_id: Mapped[str] = mapped_column(ForeignKey("video_budgets.id"), index=True, nullable=False)
    workflow_run_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    stage_key: Mapped[str] = mapped_column(String(16), nullable=False)
    task_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    provider: Mapped[str] = mapped_column(String(80), nullable=False)
    model: Mapped[str] = mapped_column(String(160), nullable=False)
    capability: Mapped[str] = mapped_column(String(80), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    pricing_variant: Mapped[str] = mapped_column(String(160), nullable=False)
    metric_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    max_units: Mapped[int] = mapped_column(Integer, nullable=False)
    rate_id: Mapped[str] = mapped_column(ForeignKey("price_rates.id"), nullable=False)
    unit_price_micros_fen: Mapped[int] = mapped_column(BigInteger, nullable=False)
    pricing_version: Mapped[int] = mapped_column(Integer, nullable=False)
    pricing_snapshot: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    reserved_fen: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="held", nullable=False)
    provider_receipt_ref: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class CostLedgerEntryModel(Base):
    __tablename__ = "cost_ledger_entries"
    __table_args__ = (
        CheckConstraint("entry_kind IN ('charge','release','adjustment','error')", name="ck_cost_ledger_kind"),
        CheckConstraint("estimated_fen >= 0 AND actual_fen >= 0", name="ck_cost_ledger_nonnegative"),
        CheckConstraint("quantity >= 0", name="ck_cost_ledger_quantity"),
        CheckConstraint("currency = 'CNY'", name="ck_cost_ledger_currency_cny"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True, nullable=False)
    budget_id: Mapped[str] = mapped_column(ForeignKey("video_budgets.id"), index=True, nullable=False)
    hold_id: Mapped[Optional[str]] = mapped_column(ForeignKey("budget_holds.id"), index=True, nullable=True)
    video_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    workflow_run_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    task_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    stage_key: Mapped[str] = mapped_column(String(16), nullable=False)
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    provider: Mapped[str] = mapped_column(String(80), nullable=False)
    model: Mapped[str] = mapped_column(String(160), nullable=False)
    metric_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unit_price: Mapped[int] = mapped_column(BigInteger, nullable=False)
    pricing_version: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_fen: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    actual_fen: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="CNY", nullable=False)
    billable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    provider_receipt_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    entry_kind: Mapped[str] = mapped_column(String(24), nullable=False)
