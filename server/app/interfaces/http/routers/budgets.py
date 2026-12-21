from __future__ import annotations

from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, Header, Query, status

from app.contexts.ai_capability_cost.adapters.sqlalchemy_service import budget_service
from app.contexts.ai_capability_cost.application.contracts import (
    PriceRateCommand,
    QuoteItem,
    ReserveCommand,
)
from app.interfaces.http.deps import get_principal, require_roles
from app.interfaces.http.schemas import (
    BudgetCreateRequest,
    BudgetListResponse,
    BudgetRead,
    HoldTransitionResponse,
    LedgerResponse,
    PriceRateCreateRequest,
    PriceRateListResponse,
    PriceRateRead,
    QuoteItemRequest,
    QuoteRequest,
    QuoteResponse,
    ReservationResponse,
    ReserveRequest,
    SettlementRequest,
)
from app.shared_kernel.errors import ValidationError
from app.shared_kernel.pagination import PageParams
from app.shared_kernel.principal import AuthContext

router = APIRouter(tags=["budgets"])
admin_principal = require_roles("owner", "admin")


def _quote_item(item: QuoteItemRequest) -> QuoteItem:
    return QuoteItem(
        provider=item.provider,
        model=item.model,
        capability=item.capability,
        unit=item.unit,
        quantity=item.quantity,
        pricing_variant=item.pricing_variant,
    )


@router.post("/budgets", response_model=BudgetRead, status_code=status.HTTP_201_CREATED)
def create_budget(
    payload: BudgetCreateRequest,
    principal: AuthContext = Depends(get_principal),
) -> dict:
    return budget_service.create_budget(principal, payload.video_id)


@router.get("/budgets", response_model=BudgetListResponse)
def list_budgets(
    page: PageParams = Depends(),
    principal: AuthContext = Depends(get_principal),
) -> dict:
    return budget_service.list_budgets(principal, page.limit, page.offset)


@router.get("/budgets/{budget_id}", response_model=BudgetRead)
def get_budget(budget_id: str, principal: AuthContext = Depends(get_principal)) -> dict:
    return budget_service.get_budget(principal, budget_id)


@router.post("/budgets/{budget_id}/quote", response_model=QuoteResponse)
def quote_budget(
    budget_id: str,
    payload: QuoteRequest,
    principal: AuthContext = Depends(get_principal),
) -> dict:
    return budget_service.quote(principal, budget_id, [_quote_item(item) for item in payload.items])


@router.post(
    "/budgets/{budget_id}/holds",
    response_model=ReservationResponse,
    status_code=status.HTTP_201_CREATED,
)
def reserve_budget(
    budget_id: str,
    payload: ReserveRequest,
    idempotency_key: Annotated[Optional[str], Header(alias="Idempotency-Key")] = None,
    principal: AuthContext = Depends(get_principal),
) -> dict:
    key = idempotency_key or payload.idempotency_key
    if not key:
        raise ValidationError("必须在 Idempotency-Key 头或请求体提供幂等键", code="idempotency_key_required")
    return budget_service.reserve(
        principal,
        budget_id,
        ReserveCommand(
            item=_quote_item(payload),
            idempotency_key=key,
            stage_key=payload.stage_key,
            attempt_no=payload.attempt_no,
            workflow_run_id=payload.workflow_run_id,
            task_id=payload.task_id,
        ),
    )


@router.post("/budgets/{budget_id}/holds/{hold_id}/settle", response_model=HoldTransitionResponse)
def settle_hold(
    budget_id: str,
    hold_id: str,
    payload: SettlementRequest,
    principal: AuthContext = Depends(admin_principal),
) -> dict:
    return budget_service.settle(
        principal, budget_id, hold_id, payload.actual_units, payload.provider_receipt_id
    )


@router.post("/budgets/{budget_id}/holds/{hold_id}/mark-uncertain", response_model=HoldTransitionResponse)
def mark_hold_uncertain(
    budget_id: str,
    hold_id: str,
    principal: AuthContext = Depends(admin_principal),
) -> dict:
    return budget_service.mark_uncertain(principal, budget_id, hold_id)


@router.post("/budgets/{budget_id}/holds/{hold_id}/release", response_model=HoldTransitionResponse)
def release_hold(
    budget_id: str,
    hold_id: str,
    principal: AuthContext = Depends(admin_principal),
) -> dict:
    return budget_service.release(principal, budget_id, hold_id)


@router.get("/budgets/{budget_id}/ledger", response_model=LedgerResponse)
def get_ledger(
    budget_id: str,
    page: PageParams = Depends(),
    stage_key: Optional[str] = Query(default=None, pattern=r"^N(?:0[1-9]|1[0-9])$"),
    provider: Optional[str] = Query(default=None, max_length=80),
    attempt_no: Optional[int] = Query(default=None, ge=1),
    principal: AuthContext = Depends(get_principal),
) -> dict:
    return budget_service.list_ledger(
        principal, budget_id, page.limit, page.offset, stage_key, provider, attempt_no
    )


@router.post("/price-rates", response_model=PriceRateRead, status_code=status.HTTP_201_CREATED, tags=["price-rates"])
def create_price_rate(
    payload: PriceRateCreateRequest,
    principal: AuthContext = Depends(admin_principal),
) -> dict:
    return budget_service.create_rate(
        principal,
        PriceRateCommand(
            provider=payload.provider,
            model=payload.model,
            capability=payload.capability,
            unit=payload.unit,
            pricing_variant=payload.pricing_variant,
            unit_price_micros_fen=payload.unit_price_micros_fen,
            effective_from=payload.effective_from,
            effective_to=payload.effective_to,
            max_units=payload.max_units,
            source_url=payload.source_url,
            source_verified_at=payload.source_verified_at,
            tax_mode=payload.tax_mode,
        ),
    )


@router.get("/price-rates", response_model=PriceRateListResponse, tags=["price-rates"])
def list_price_rates(
    page: PageParams = Depends(),
    active_only: bool = Query(default=False),
    principal: AuthContext = Depends(get_principal),
) -> dict:
    return budget_service.list_rates(principal, page.limit, page.offset, active_only)


@router.post("/price-rates/{rate_id}/retire", response_model=PriceRateRead, tags=["price-rates"])
def retire_price_rate(
    rate_id: str,
    principal: AuthContext = Depends(admin_principal),
) -> dict:
    return budget_service.retire_rate(principal, rate_id)
