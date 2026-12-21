from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Tuple

from app.shared_kernel.errors import BudgetBlockedError, BudgetExceededError, ConflictError, ValidationError
from app.shared_kernel.money import HARD_CAP_FEN

RESERVED_HOLD_STATUSES = frozenset({"held", "settling"})
TERMINAL_HOLD_STATUSES = frozenset({"settled", "released", "exception"})


@dataclass(frozen=True)
class BudgetCounters:
    limit_fen: int
    spent_fen: int
    reserved_fen: int
    uncertain_fen: int
    overage_fen: int = 0
    status: str = "active"
    billing_exception: bool = False

    @property
    def remaining_fen(self) -> int:
        return self.limit_fen - self.spent_fen - self.reserved_fen - self.uncertain_fen

    @property
    def committed_capacity_fen(self) -> int:
        return self.spent_fen + self.reserved_fen + self.uncertain_fen


@dataclass(frozen=True)
class Settlement:
    counters: BudgetCounters
    booked_fen: int
    overage_fen: int
    actual_fen: int
    billing_exception: bool


def assert_invariant(counters: BudgetCounters) -> None:
    integers = (
        counters.limit_fen,
        counters.spent_fen,
        counters.reserved_fen,
        counters.uncertain_fen,
        counters.overage_fen,
    )
    if any(isinstance(value, bool) or not isinstance(value, int) for value in integers):
        raise ValidationError("预算计数必须为整数分")
    if min(integers) < 0:
        raise ValidationError("预算计数不能为负数", code="budget_invariant_violation")
    if counters.limit_fen > HARD_CAP_FEN:
        raise ValidationError("单视频预算硬上限不可超过 1000 分", code="hard_cap_violation")
    if counters.committed_capacity_fen > counters.limit_fen:
        raise BudgetExceededError(
            "预算不变量被破坏",
            code="budget_invariant_violation",
            details={"counters": counters.__dict__},
        )


def _recalculate(counters: BudgetCounters) -> BudgetCounters:
    assert_invariant(counters)
    if counters.status == "closed":
        return counters
    if counters.billing_exception:
        status = "budget_blocked"
    elif counters.remaining_fen == 0 and counters.committed_capacity_fen > 0:
        status = "exhausted"
    else:
        status = "active"
    return replace(counters, status=status)


def reserve(counters: BudgetCounters, amount_fen: int) -> BudgetCounters:
    assert_invariant(counters)
    if isinstance(amount_fen, bool) or not isinstance(amount_fen, int) or amount_fen <= 0:
        raise ValidationError("预留金额必须为正整数分", code="invalid_reservation")
    if counters.status == "closed":
        raise BudgetBlockedError("该视频预算已关闭", details={"status": counters.status})
    if counters.status == "budget_blocked" or counters.billing_exception:
        raise BudgetBlockedError(
            "该视频预算已触发账单异常或阻断，后续付费调用已停止",
            details={
                "status": counters.status,
                "billing_exception": counters.billing_exception,
                "spent_fen": counters.spent_fen,
                "reserved_fen": counters.reserved_fen,
                "uncertain_fen": counters.uncertain_fen,
                "remaining_fen": counters.remaining_fen,
            },
        )
    if amount_fen > counters.remaining_fen:
        raise BudgetExceededError(
            details={
                "requested_fen": amount_fen,
                "remaining_fen": counters.remaining_fen,
                "spent_fen": counters.spent_fen,
                "reserved_fen": counters.reserved_fen,
                "uncertain_fen": counters.uncertain_fen,
                "limit_fen": counters.limit_fen,
                "shortfall_fen": amount_fen - counters.remaining_fen,
            }
        )
    updated = replace(counters, reserved_fen=counters.reserved_fen + amount_fen)
    return _recalculate(updated)


def _remove_active_hold(counters: BudgetCounters, hold_status: str, reserved_fen: int) -> BudgetCounters:
    assert_invariant(counters)
    if counters.status == "closed":
        raise ConflictError("预算已关闭", code="budget_closed")
    if reserved_fen < 0:
        raise ValidationError("预留金额不能为负")
    if hold_status in RESERVED_HOLD_STATUSES:
        if reserved_fen > counters.reserved_fen:
            raise BudgetExceededError("预留余额小于 hold 金额", code="budget_invariant_violation")
        return replace(counters, reserved_fen=counters.reserved_fen - reserved_fen)
    if hold_status == "uncertain":
        if reserved_fen > counters.uncertain_fen:
            raise BudgetExceededError("不确定余额小于 hold 金额", code="budget_invariant_violation")
        return replace(counters, uncertain_fen=counters.uncertain_fen - reserved_fen)
    raise ConflictError("hold 已处于终态", code="hold_already_terminal")


def mark_uncertain(counters: BudgetCounters, hold_status: str, reserved_fen: int) -> BudgetCounters:
    base = _remove_active_hold(counters, hold_status, reserved_fen)
    updated = replace(base, uncertain_fen=base.uncertain_fen + reserved_fen)
    return _recalculate(updated)


def release_hold(counters: BudgetCounters, hold_status: str, reserved_fen: int) -> BudgetCounters:
    base = _remove_active_hold(counters, hold_status, reserved_fen)
    return _recalculate(base)


def settle_hold(
    counters: BudgetCounters, hold_status: str, reserved_fen: int, actual_fen: int
) -> Settlement:
    if isinstance(actual_fen, bool) or not isinstance(actual_fen, int) or actual_fen < 0:
        raise ValidationError("实际计费必须为非负整数分", code="invalid_actual_cost")
    base = _remove_active_hold(counters, hold_status, reserved_fen)
    capacity = base.remaining_fen
    booked = min(actual_fen, capacity)
    overage = actual_fen - booked
    exception = actual_fen > reserved_fen or overage > 0
    updated = replace(
        base,
        spent_fen=base.spent_fen + booked,
        overage_fen=base.overage_fen + overage,
        billing_exception=base.billing_exception or exception,
    )
    updated = _recalculate(updated)
    return Settlement(
        counters=updated,
        booked_fen=booked,
        overage_fen=overage,
        actual_fen=actual_fen,
        billing_exception=exception,
    )
