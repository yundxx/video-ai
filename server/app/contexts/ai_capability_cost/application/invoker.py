from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional, Protocol

from app.contexts.ai_capability_cost.application.contracts import (
    BudgetUseCases,
    QuoteItem,
    ReserveCommand,
)
from app.shared_kernel.errors import ConflictError
from app.shared_kernel.principal import AuthContext


class ProviderRejectedUnbilled(Exception):
    """The provider definitively rejected before billing; reservation may be released."""


class ProviderTimeout(Exception):
    """No receipt arrived; reservation must remain in uncertain exposure until reconciled."""


class ProviderUncertainFailure(Exception):
    """Outcome is ambiguous; reservation must remain in uncertain exposure."""


@dataclass(frozen=True)
class ProviderReceipt:
    actual_units: int
    provider_receipt_id: Optional[str] = None


class ProviderAdapterPort(Protocol):
    def invoke(self, *, hold_id: str, request: Dict[str, Any]) -> ProviderReceipt: ...


@dataclass(frozen=True)
class InvocationOutcome:
    status: str
    hold: Dict[str, Any]
    budget: Dict[str, Any]
    adapter_called: bool
    provider_receipt_id: Optional[str] = None


class BudgetedProviderInvoker:
    """The only application path authorized to hand a paid request to a provider adapter."""

    def __init__(self, budget: BudgetUseCases) -> None:
        self.budget = budget

    def invoke(
        self,
        principal: AuthContext,
        budget_id: str,
        item: QuoteItem,
        *,
        idempotency_key: str,
        stage_key: str,
        attempt_no: int,
        request: Dict[str, Any],
        workflow_run_id: Optional[str] = None,
        task_id: Optional[str] = None,
        adapter: ProviderAdapterPort,
    ) -> InvocationOutcome:
        reservation = self.budget.reserve(
            principal,
            budget_id,
            ReserveCommand(
                item=item,
                idempotency_key=idempotency_key,
                stage_key=stage_key,
                attempt_no=attempt_no,
                workflow_run_id=workflow_run_id,
                task_id=task_id,
            ),
        )
        hold = reservation["hold"]
        if hold["status"] != "held":
            # A replayed terminal hold never authorizes a second provider call.
            return InvocationOutcome(
                status=f"skipped_{hold['status']}",
                hold=hold,
                budget=reservation["budget"],
                adapter_called=False,
            )
        try:
            started = self.budget.begin_settling(principal, budget_id, hold["id"])
        except ConflictError as exc:
            if exc.code == "hold_expired":
                uncertain = self.budget.mark_uncertain(principal, budget_id, hold["id"])
                return InvocationOutcome(
                    status="uncertain",
                    hold=uncertain["hold"],
                    budget=uncertain["budget"],
                    adapter_called=False,
                )
            raise
        hold = started["hold"]
        try:
            receipt = adapter.invoke(hold_id=hold["id"], request=request)
        except ProviderRejectedUnbilled:
            released = self.budget.release(principal, budget_id, hold["id"])
            return InvocationOutcome(
                status="released",
                hold=released["hold"],
                budget=released["budget"],
                adapter_called=True,
            )
        except (ProviderTimeout, ProviderUncertainFailure, TimeoutError):
            uncertain = self.budget.mark_uncertain(principal, budget_id, hold["id"])
            return InvocationOutcome(
                status="uncertain",
                hold=uncertain["hold"],
                budget=uncertain["budget"],
                adapter_called=True,
            )
        settled = self.budget.settle(
            principal,
            budget_id,
            hold["id"],
            receipt.actual_units,
            receipt.provider_receipt_id,
        )
        status = "billing_exception" if settled["hold"]["status"] == "exception" else "settled"
        return InvocationOutcome(
            status=status,
            hold=settled["hold"],
            budget=settled["budget"],
            adapter_called=True,
            provider_receipt_id=receipt.provider_receipt_id,
        )
