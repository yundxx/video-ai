from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from app.contexts.ai_capability_cost.domain.budget import (
    BudgetCounters,
    assert_invariant,
    mark_uncertain,
    release_hold,
    reserve,
    settle_hold,
)
from app.contexts.ai_capability_cost.domain.pricing import (
    PriceRateSnapshot,
    validate_rate_for_use,
    worst_case_fen,
)
from app.contexts.workspace_assets.domain.security import (
    encode_invitation_token,
    encode_refresh_token,
    hash_password,
    hash_token,
    normalize_email,
    parse_invitation_token,
    parse_refresh_token,
    verify_password,
)
from app.shared_kernel.errors import BudgetBlockedError, BudgetExceededError, PricingUnknownError, ValidationError
from app.shared_kernel.events import TaskEnvelope
from app.shared_kernel.money import ceil_cost_fen, validate_tenant_limit

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)


def rate(**changes) -> PriceRateSnapshot:
    base = PriceRateSnapshot(
        id="rate-1",
        provider="fixture",
        model="fixture-text",
        capability="llm",
        unit="tokens",
        pricing_variant="default",
        unit_price_micros_fen=1_500_000,
        currency="CNY",
        tax_mode="tax_inclusive",
        effective_from=NOW - timedelta(hours=1),
        effective_to=NOW + timedelta(hours=1),
        status="active",
        pricing_version=1,
        max_units=1000,
    )
    return replace(base, **changes)


def validate(value: PriceRateSnapshot | None, **overrides) -> PriceRateSnapshot:
    args = {
        "now": NOW,
        "provider": "fixture",
        "model": "fixture-text",
        "capability": "llm",
        "unit": "tokens",
        "pricing_variant": "default",
        "quantity": 10,
    }
    args.update(overrides)
    return validate_rate_for_use(value, **args)


@pytest.mark.parametrize(
    ("quantity", "micros", "expected"),
    [
        (1, 1, 1),
        (1, 1_000_000, 1),
        (3, 500_000, 2),
        (101, 333_334, 34),
        (1_000_000, 333_334, 333_334),
        (7, 1, 1),
    ],
)
def test_charge_rounds_up_with_integer_only_math(quantity: int, micros: int, expected: int) -> None:
    assert ceil_cost_fen(quantity, micros) == expected


@pytest.mark.parametrize(("quantity", "micros"), [(0, 10), (-1, 10), (1, 0), (1, -1), (True, 1)])
def test_invalid_charge_inputs_are_rejected(quantity: int, micros: int) -> None:
    with pytest.raises(ValidationError):
        ceil_cost_fen(quantity, micros)


@pytest.mark.parametrize("limit", [-1, 1001, 1500, True])
def test_tenant_limit_never_above_hard_cap(limit: int) -> None:
    with pytest.raises(ValidationError) as caught:
        validate_tenant_limit(limit)
    assert caught.value.code in {"hard_cap_violation", "validation_error"}


@pytest.mark.parametrize("limit", [0, 1, 999, 1000])
def test_tenant_can_choose_at_or_below_cap(limit: int) -> None:
    assert validate_tenant_limit(limit) == limit


def test_rate_validation_covers_missing_expired_future_retired_variant_and_quantity() -> None:
    valid = validate(rate())
    assert worst_case_fen(valid, 10) == 15

    cases = [
        (None, {}, "rate_not_found"),
        (rate(effective_to=NOW), {}, "rate_expired"),
        (rate(effective_from=NOW + timedelta(seconds=1)), {}, "rate_not_yet_effective"),
        (rate(status="retired"), {}, "rate_not_active"),
        (rate(max_units=9), {"quantity": 10}, "quantity_exceeds_rate_coverage"),
        (rate(model="other"), {"model": "fixture-text"}, "rate_parameters_not_covered"),
        (rate(pricing_variant="1080p"), {}, "rate_parameters_not_covered"),
        (rate(unit="seconds"), {}, "rate_parameters_not_covered"),
        (rate(unit_price_micros_fen=0), {}, "invalid_rate_price"),
    ]
    for candidate, overrides, reason in cases:
        with pytest.raises(PricingUnknownError) as caught:
            validate(candidate, **overrides)
        assert caught.value.code == "pricing_unknown"
        assert caught.value.details["reason"] == reason


def test_budget_reserve_never_exceeds_limit() -> None:
    initial = BudgetCounters(limit_fen=1000, spent_fen=0, reserved_fen=0, uncertain_fen=0)
    first = reserve(initial, 600)
    assert first.reserved_fen == 600
    assert first.remaining_fen == 400
    second = reserve(first, 400)
    assert second.status == "exhausted"
    assert second.remaining_fen == 0
    with pytest.raises(BudgetExceededError) as caught:
        reserve(second, 1)
    assert caught.value.details["shortfall_fen"] == 1
    assert initial.reserved_fen == 0  # pure domain transition leaves previous snapshot intact


def test_budget_invariant_blocks_illegal_states_and_hard_cap() -> None:
    with pytest.raises(ValidationError) as caught:
        assert_invariant(BudgetCounters(1001, 0, 0, 0))
    assert caught.value.code == "hard_cap_violation"
    with pytest.raises(BudgetExceededError) as caught:
        assert_invariant(BudgetCounters(1000, 900, 50, 51))
    assert caught.value.code == "budget_invariant_violation"
    with pytest.raises(ValidationError):
        reserve(BudgetCounters(1000, 0, 0, 0), 0)


def test_settle_actual_less_than_reservation_releases_difference() -> None:
    reserved = reserve(BudgetCounters(1000, 0, 0, 0), 100)
    result = settle_hold(reserved, "settling", 100, 37)
    assert result.booked_fen == 37
    assert result.overage_fen == 0
    assert not result.billing_exception
    assert result.counters == BudgetCounters(1000, 37, 0, 0, status="active")
    assert result.counters.remaining_fen == 963


def test_settle_actual_above_reservation_blocks_even_with_capacity() -> None:
    reserved = reserve(BudgetCounters(1000, 0, 0, 0), 100)
    result = settle_hold(reserved, "held", 100, 150)
    assert result.booked_fen == 150
    assert result.overage_fen == 0
    assert result.billing_exception
    assert result.counters.spent_fen == 150
    assert result.counters.status == "budget_blocked"
    with pytest.raises(BudgetBlockedError):
        reserve(result.counters, 1)


def test_unbudgeted_provider_overage_is_audited_without_breaking_hard_cap() -> None:
    reserved = reserve(BudgetCounters(1000, 900, 0, 0), 50)
    result = settle_hold(reserved, "settling", 50, 200)
    assert result.booked_fen == 100
    assert result.overage_fen == 100
    assert result.actual_fen == 200
    assert result.counters.spent_fen == 1000
    assert result.counters.overage_fen == 100
    assert result.counters.spent_fen + result.counters.reserved_fen + result.counters.uncertain_fen == 1000
    assert result.counters.status == "budget_blocked"
    assert result.counters.billing_exception


def test_uncertain_moves_reservation_and_can_be_reconciled_to_settle_or_release() -> None:
    reserved = reserve(BudgetCounters(1000, 100, 0, 0), 200)
    uncertain = mark_uncertain(reserved, "settling", 200)
    assert uncertain.reserved_fen == 0
    assert uncertain.uncertain_fen == 200
    assert uncertain.remaining_fen == 700
    settled = settle_hold(uncertain, "uncertain", 200, 60)
    assert settled.counters == BudgetCounters(1000, 160, 0, 0, status="active")
    released = release_hold(uncertain, "uncertain", 200)
    assert released == BudgetCounters(1000, 100, 0, 0, status="active")
    with pytest.raises(Exception):
        release_hold(mark_uncertain(reserved, "held", 200), "held", 1)


def test_password_hash_and_token_codecs() -> None:
    encoded = hash_password("correct horse battery")
    assert encoded.startswith("pbkdf2_sha256$600000$")
    assert verify_password("correct horse battery", encoded)
    assert not verify_password("wrong horse battery", encoded)
    assert "correct horse" not in encoded
    with pytest.raises(ValueError):
        hash_password("short", iterations=1000)
    with pytest.raises(ValueError):
        hash_password("correct horse battery", iterations=1)
    assert normalize_email("  User@Example.COM ") == "user@example.com"
    assert len(hash_token("abc")) == 64
    refresh = encode_refresh_token("tenant-a", "token-a", "x" * 32)
    assert parse_refresh_token(refresh) == ("tenant-a", "token-a", "x" * 32)
    with pytest.raises(ValueError):
        parse_refresh_token("not-a-token")
    invite = encode_invitation_token("invite-a", "y" * 32)
    assert parse_invitation_token(invite) == ("invite-a", "y" * 32)


def test_task_envelope_has_revision_attempt_and_fencing_contract() -> None:
    envelope = TaskEnvelope(
        task_id="task-1",
        tenant_id="tenant-a",
        workflow_run_id="run-1",
        stage_key="N04",
        input_revision=3,
        attempt_no=2,
        idempotency_key="run-1/N04/3/2",
        deadline_at=NOW,
        correlation_id="corr-1",
        lease_token="lease",
        fencing_token=7,
    )
    assert envelope.input_revision == 3
    assert envelope.fencing_token == 7
    with pytest.raises(ValueError):
        replace(envelope, attempt_no=0)
    with pytest.raises(ValueError):
        replace(envelope, stage_key="N20")
