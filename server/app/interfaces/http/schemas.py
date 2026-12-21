from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ErrorBody(BaseModel):
    code: str
    message: str
    details: Dict[str, Any] = Field(default_factory=dict)
    request_id: str


class ErrorEnvelope(BaseModel):
    error: ErrorBody


class MembershipRead(BaseModel):
    tenant_id: str
    tenant_name: str
    role: str
    membership_id: str


class UserRead(BaseModel):
    id: str
    email: str
    display_name: str
    created_at: str


class TenantRead(BaseModel):
    id: str
    name: str
    slug: str
    default_video_limit_fen: int
    created_at: str


class SessionResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserRead
    active_tenant_id: str
    membership_id: str
    role: str
    tenant: TenantRead
    memberships: List[MembershipRead]


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=256)
    display_name: str = Field(min_length=1, max_length=120)
    tenant_name: str = Field(min_length=1, max_length=160)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)
    tenant_id: Optional[str] = None


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=4096)


class SwitchTenantRequest(BaseModel):
    tenant_id: str = Field(min_length=1, max_length=64)


class MeResponse(BaseModel):
    user: UserRead
    active_tenant_id: str
    membership_id: str
    role: str
    tenant: TenantRead
    memberships: List[MembershipRead]


class InvitationCreateRequest(BaseModel):
    email: EmailStr
    role: Literal["admin", "reviewer", "creator", "operator"]


class InvitationRead(BaseModel):
    id: str
    email: str
    role: str
    expires_at: str
    accepted_at: Optional[str]
    revoked_at: Optional[str]
    created_at: str


class InvitationCreated(InvitationRead):
    token: str


class InvitationAcceptRequest(BaseModel):
    token: str = Field(min_length=20, max_length=4096)


class TenantUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    default_video_limit_fen: Optional[int] = Field(default=None, ge=0, le=1000)


class BudgetCreateRequest(BaseModel):
    video_id: Optional[str] = Field(default=None, min_length=1, max_length=64)


class BudgetRead(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    video_id: str
    created_by: str
    limit_fen: int
    spent_fen: int
    reserved_fen: int
    uncertain_fen: int
    overage_fen: int
    remaining_fen: int
    committed_fen: int
    total_billed_fen: int
    currency: str
    status: str
    billing_exception: bool
    billing_exception_reason: Optional[str]
    hard_cap_fen: int = 1000
    version: int
    created_at: str
    updated_at: str


class BudgetAggregate(BaseModel):
    budget_count: int
    limit_fen: int
    spent_fen: int
    reserved_fen: int
    uncertain_fen: int
    overage_fen: int
    remaining_fen: int
    total_billed_fen: int


class BudgetListResponse(BaseModel):
    items: List[BudgetRead]
    total: int
    limit: int
    offset: int
    aggregate: BudgetAggregate


class QuoteItemRequest(BaseModel):
    provider: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=160)
    capability: str = Field(min_length=1, max_length=80)
    unit: Literal["tokens", "chars", "seconds", "images", "requests"]
    quantity: int = Field(ge=1, le=1_000_000_000)
    pricing_variant: str = Field(default="default", min_length=1, max_length=160)


class QuoteRequest(BaseModel):
    items: List[QuoteItemRequest] = Field(min_length=1, max_length=50)


class QuoteLine(BaseModel):
    index: int
    provider: str
    model: str
    capability: str
    unit: str
    pricing_variant: str
    quantity: int
    priced: bool
    quoted_fen: Optional[int]
    rate_id: Optional[str]
    pricing_version: Optional[int]
    reason: Optional[str]


class QuoteResponse(BaseModel):
    budget_id: str
    priced: bool
    affordable: bool
    blocked: bool
    block_reason: Optional[str]
    items: List[QuoteLine]
    total_fen: Optional[int]
    available_fen: int
    shortfall_fen: Optional[int]
    suggestions: List[str]
    pricing_version_set: List[int]
    quoted_at: str


class ReserveRequest(QuoteItemRequest):
    idempotency_key: Optional[str] = Field(default=None, min_length=1, max_length=160)
    stage_key: str = Field(pattern=r"^N(?:0[1-9]|1[0-9])$")
    attempt_no: int = Field(default=1, ge=1, le=100000)
    workflow_run_id: Optional[str] = Field(default=None, max_length=64)
    task_id: Optional[str] = Field(default=None, max_length=64)


class HoldRead(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    budget_id: str
    workflow_run_id: Optional[str]
    stage_key: str
    task_id: Optional[str]
    attempt_no: int
    idempotency_key: str
    provider: str
    model: str
    capability: str
    unit: str
    pricing_variant: str
    max_units: int
    rate_id: str
    unit_price_micros_fen: int
    pricing_version: int
    pricing_snapshot: Dict[str, Any]
    reserved_fen: int
    status: str
    provider_receipt_ref: Optional[str]
    expires_at: str
    created_at: str
    updated_at: str


class ReservationResponse(BaseModel):
    hold: HoldRead
    budget: BudgetRead
    replayed: bool


class SettlementRequest(BaseModel):
    actual_units: int = Field(ge=0, le=1_000_000_000)
    provider_receipt_id: Optional[str] = Field(default=None, max_length=255)


class HoldTransitionResponse(BaseModel):
    hold: HoldRead
    budget: BudgetRead
    replayed: bool


class LedgerEntryRead(BaseModel):
    id: str
    budget_id: str
    hold_id: Optional[str]
    video_id: str
    workflow_run_id: Optional[str]
    task_id: Optional[str]
    stage_key: str
    attempt_no: int
    provider: str
    model: str
    metric_kind: str
    quantity: int
    unit_price: int
    pricing_version: int
    estimated_fen: int
    actual_fen: int
    currency: str
    billable: bool
    provider_receipt_id: Optional[str]
    occurred_at: str
    entry_kind: str


class LedgerResponse(BaseModel):
    items: List[LedgerEntryRead]
    total: int
    limit: int
    offset: int
    total_charge_fen: int


class PriceRateCreateRequest(BaseModel):
    provider: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=160)
    capability: str = Field(min_length=1, max_length=80)
    unit: Literal["tokens", "chars", "seconds", "images", "requests"]
    pricing_variant: str = Field(default="default", min_length=1, max_length=160)
    unit_price_micros_fen: int = Field(gt=0, le=10**15)
    effective_from: Optional[datetime] = None
    effective_to: Optional[datetime] = None
    max_units: Optional[int] = Field(default=None, gt=0, le=1_000_000_000)
    source_url: str = Field(min_length=1, max_length=1000)
    source_verified_at: datetime
    tax_mode: str = Field(default="tax_inclusive", min_length=1, max_length=32)


class PriceRateRead(BaseModel):
    id: str
    provider: str
    model: str
    capability: str
    unit: str
    pricing_variant: str
    unit_price_micros_fen: int
    currency: str
    tax_mode: str
    effective_from: str
    effective_to: Optional[str]
    max_units: Optional[int]
    source_url: str
    source_verified_at: str
    status: str
    pricing_version: int
    created_at: str


class PriceRateListResponse(BaseModel):
    items: List[PriceRateRead]
    total: int
    limit: int
    offset: int


class SystemStatusResponse(BaseModel):
    status: str
    version: str
    environment: str
    database: str
    redis: str
    ffmpeg: str
    ffmpeg_version: Optional[str]
    chromium: str
    dashscope: str
    minimax: str
    voxcpm: str
    longcat_video: str
    budget_hard_cap_fen: int = 1000
    budget_currency: str = "CNY"
    paid_provider_calls_enabled: bool = False
    m0_notes: List[str]
