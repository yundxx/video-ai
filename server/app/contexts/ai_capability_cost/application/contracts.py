from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Optional, Protocol

from app.shared_kernel.principal import AuthContext


@dataclass(frozen=True)
class QuoteItem:
    provider: str
    model: str
    capability: str
    unit: str
    quantity: int
    pricing_variant: str = "default"


@dataclass(frozen=True)
class PriceRateCommand:
    provider: str
    model: str
    capability: str
    unit: str
    pricing_variant: str
    unit_price_micros_fen: int
    effective_from: Optional[datetime]
    effective_to: Optional[datetime]
    max_units: Optional[int]
    source_url: str
    source_verified_at: datetime
    tax_mode: str = "tax_inclusive"


@dataclass(frozen=True)
class ReserveCommand:
    item: QuoteItem
    idempotency_key: str
    stage_key: str
    attempt_no: int = 1
    workflow_run_id: Optional[str] = None
    task_id: Optional[str] = None


class BudgetUseCases(Protocol):
    def create_budget(self, principal: AuthContext, video_id: Optional[str]) -> Dict[str, Any]: ...
    def list_budgets(self, principal: AuthContext, limit: int, offset: int) -> Dict[str, Any]: ...
    def get_budget(self, principal: AuthContext, budget_id: str) -> Dict[str, Any]: ...
    def quote(self, principal: AuthContext, budget_id: str, items: list[QuoteItem]) -> Dict[str, Any]: ...
    def reserve(self, principal: AuthContext, budget_id: str, command: ReserveCommand) -> Dict[str, Any]: ...
    def begin_settling(self, principal: AuthContext, budget_id: str, hold_id: str) -> Dict[str, Any]: ...
    def settle(self, principal: AuthContext, budget_id: str, hold_id: str, actual_units: int, provider_receipt_id: Optional[str]) -> Dict[str, Any]: ...
    def mark_uncertain(self, principal: AuthContext, budget_id: str, hold_id: str) -> Dict[str, Any]: ...
    def release(self, principal: AuthContext, budget_id: str, hold_id: str) -> Dict[str, Any]: ...
    def list_ledger(self, principal: AuthContext, budget_id: str, limit: int, offset: int, stage_key: Optional[str] = None, provider: Optional[str] = None, attempt_no: Optional[int] = None) -> Dict[str, Any]: ...
    def create_rate(self, principal: AuthContext, command: PriceRateCommand) -> Dict[str, Any]: ...
    def list_rates(self, principal: AuthContext, limit: int, offset: int, active_only: bool = False) -> Dict[str, Any]: ...
    def retire_rate(self, principal: AuthContext, rate_id: str) -> Dict[str, Any]: ...
