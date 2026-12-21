from __future__ import annotations

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.contexts.ai_capability_cost.adapters.sqlalchemy_service import budget_service
from app.contexts.ai_capability_cost.application.contracts import QuoteItem, ReserveCommand
from app.contexts.ai_capability_cost.application.invoker import (
    BudgetedProviderInvoker,
    ProviderReceipt,
    ProviderRejectedUnbilled,
    ProviderTimeout,
)
from app.platform.messaging.worker import InMemoryPublisher, OutboxWorker
from app.shared_kernel.errors import BudgetBlockedError, BudgetExceededError, PricingUnknownError
from app.shared_kernel.principal import AuthContext
from conftest import auth_header

APP_DSN = "postgresql://cloudcut_app:cloudcut_local_dev@127.0.0.1:55432/cloudcut_test"
OWNER_DSN = "postgresql://cloudcut_owner@127.0.0.1:55432/cloudcut_test"


def principal_of(session: Dict[str, Any], role: str | None = None) -> AuthContext:
    return AuthContext(
        user_id=session["user"]["id"],
        tenant_id=session["active_tenant_id"],
        membership_id=session["membership_id"],
        role=role or session["role"],
        email=session["user"]["email"],
    )


def create_budget(client: TestClient, session: dict, video_id: str | None = None) -> dict:
    response = client.post(
        "/api/v1/budgets",
        headers=auth_header(session),
        json={"video_id": video_id or f"video-{uuid.uuid4().hex[:10]}"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_rate(
    client: TestClient,
    session: dict,
    *,
    provider: str = "fixture",
    model: str = "fixture-text",
    capability: str = "llm",
    unit: str = "chars",
    variant: str = "default",
    micros: int = 1_000_000,
    max_units: int | None = 10000,
    effective_from: datetime | None = None,
    effective_to: datetime | None = None,
) -> dict:
    now = datetime.now(timezone.utc)
    body: Dict[str, Any] = {
        "provider": provider,
        "model": model,
        "capability": capability,
        "unit": unit,
        "pricing_variant": variant,
        "unit_price_micros_fen": micros,
        "max_units": max_units,
        "source_url": "https://example.invalid/price-fixtures/m0",
        "source_verified_at": now.isoformat(),
    }
    if effective_from is not None:
        body["effective_from"] = effective_from.isoformat()
    if effective_to is not None:
        body["effective_to"] = effective_to.isoformat()
    response = client.post("/api/v1/price-rates", headers=auth_header(session), json=body)
    assert response.status_code == 201, response.text
    return response.json()


def quote_item(
    provider: str = "fixture",
    model: str = "fixture-text",
    capability: str = "llm",
    unit: str = "chars",
    variant: str = "default",
    quantity: int = 10,
) -> QuoteItem:
    return QuoteItem(
        provider=provider,
        model=model,
        capability=capability,
        unit=unit,
        pricing_variant=variant,
        quantity=quantity,
    )


def reserve_body(item: QuoteItem, key: str, stage: str = "N04", attempt_no: int = 1) -> dict:
    return {
        "provider": item.provider,
        "model": item.model,
        "capability": item.capability,
        "unit": item.unit,
        "pricing_variant": item.pricing_variant,
        "quantity": item.quantity,
        "idempotency_key": key,
        "stage_key": stage,
        "attempt_no": attempt_no,
        "workflow_run_id": "run-fixture-1",
        "task_id": f"task-{stage}-{attempt_no}",
    }


def test_quote_rounds_up_and_rejects_missing_expired_retired_future_and_uncovered(client: TestClient, register) -> None:
    session = register()
    budget = create_budget(client, session)
    budget_id = budget["id"]
    headers = auth_header(session)
    url = f"/api/v1/budgets/{budget_id}/quote"

    missing = client.post(url, headers=headers, json={"items": [{"provider": "fixture", "model": "fixture-text", "capability": "llm", "unit": "chars", "quantity": 101}]})
    assert missing.status_code == 200
    assert missing.json()["priced"] is False
    assert missing.json()["affordable"] is False
    assert missing.json()["block_reason"] == "rate_not_found"
    assert missing.json()["items"][0]["reason"] == "rate_not_found"
    assert missing.json()["suggestions"]

    now = datetime.now(timezone.utc)
    active = create_rate(client, session, micros=333_334, max_units=1000, effective_from=now - timedelta(hours=1), effective_to=now + timedelta(hours=1))
    assert active["pricing_version"] == 1
    second = create_rate(client, session, micros=333_334, max_units=1000, effective_from=now - timedelta(hours=1), effective_to=now + timedelta(hours=1))
    assert second["pricing_version"] == 2
    priced = client.post(url, headers=headers, json={"items": [{"provider": "fixture", "model": "fixture-text", "capability": "llm", "unit": "chars", "quantity": 101}]})
    assert priced.status_code == 200
    assert priced.json()["priced"] is True
    assert priced.json()["affordable"] is True
    assert priced.json()["total_fen"] == 34
    assert priced.json()["available_fen"] == 1000
    assert priced.json()["pricing_version_set"] == [2]

    over_units = client.post(url, headers=headers, json={"items": [{"provider": "fixture", "model": "fixture-text", "capability": "llm", "unit": "chars", "quantity": 1001}]})
    assert over_units.json()["priced"] is False
    assert over_units.json()["items"][0]["reason"] == "quantity_exceeds_rate_coverage"
    wrong_variant = client.post(url, headers=headers, json={"items": [{"provider": "fixture", "model": "fixture-text", "capability": "llm", "unit": "chars", "quantity": 10, "pricing_variant": "1080p"}]})
    assert wrong_variant.json()["items"][0]["reason"] == "rate_not_found"

    create_rate(client, session, model="expired-model", effective_from=now - timedelta(hours=2), effective_to=now - timedelta(hours=1))
    expired = client.post(url, headers=headers, json={"items": [{"provider": "fixture", "model": "expired-model", "capability": "llm", "unit": "chars", "quantity": 10}]})
    assert expired.json()["items"][0]["reason"] == "rate_expired"

    retired_rate = create_rate(client, session, model="retired-model")
    retired = client.post(f"/api/v1/price-rates/{retired_rate['id']}/retire", headers=headers)
    assert retired.status_code == 200 and retired.json()["status"] == "retired"
    retired_quote = client.post(url, headers=headers, json={"items": [{"provider": "fixture", "model": "retired-model", "capability": "llm", "unit": "chars", "quantity": 10}]})
    assert retired_quote.json()["items"][0]["reason"] == "rate_not_active"

    create_rate(client, session, model="future-model", effective_from=now + timedelta(hours=2), effective_to=now + timedelta(hours=3))
    future = client.post(url, headers=headers, json={"items": [{"provider": "fixture", "model": "future-model", "capability": "llm", "unit": "chars", "quantity": 10}]})
    assert future.json()["items"][0]["reason"] == "rate_not_yet_effective"


class SpyAdapter:
    def __init__(self, result: Any = None, error: Exception | None = None) -> None:
        self.calls: List[str] = []
        self.result = result
        self.error = error

    def invoke(self, *, hold_id: str, request: Dict[str, Any]) -> ProviderReceipt:
        self.calls.append(hold_id)
        if self.error is not None:
            raise self.error
        return self.result or ProviderReceipt(actual_units=1, provider_receipt_id="receipt-spy")


def test_plan_exceeded_and_unknown_rate_never_reach_provider_adapter(client: TestClient, register) -> None:
    session = register()
    principal = principal_of(session)
    budget = create_budget(client, session)
    create_rate(client, session, unit="requests", micros=100_000_000, max_units=20)
    headers = auth_header(session)
    quote = client.post(
        f"/api/v1/budgets/{budget['id']}/quote",
        headers=headers,
        json={"items": [{"provider": "fixture", "model": "fixture-text", "capability": "llm", "unit": "requests", "quantity": 11}]},
    ).json()
    assert quote["priced"] is True
    assert quote["affordable"] is False
    assert quote["total_fen"] == 1100
    assert quote["available_fen"] == 1000
    assert quote["shortfall_fen"] == 100
    assert quote["suggestions"]

    invoker = BudgetedProviderInvoker(budget_service)
    spy = SpyAdapter()
    with pytest.raises(BudgetExceededError):
        invoker.invoke(
            principal,
            budget["id"],
            quote_item(unit="requests", quantity=11),
            idempotency_key="plan-over-budget",
            stage_key="N09",
            attempt_no=1,
            request={"fixture": True},
            adapter=spy,
        )
    assert spy.calls == []
    with pytest.raises(PricingUnknownError):
        invoker.invoke(
            principal,
            budget["id"],
            quote_item(model="unknown-model", unit="requests", quantity=1),
            idempotency_key="unknown-rate",
            stage_key="N09",
            attempt_no=1,
            request={"fixture": True},
            adapter=spy,
        )
    assert spy.calls == []
    unchanged = client.get(f"/api/v1/budgets/{budget['id']}", headers=headers).json()
    assert unchanged["spent_fen"] == 0
    assert unchanged["reserved_fen"] == 0
    assert unchanged["uncertain_fen"] == 0


def test_atomic_hold_idempotency_settlement_release_and_filtered_ledger(client: TestClient, register) -> None:
    session = register()
    headers = auth_header(session)
    budget = create_budget(client, session)
    budget_id = budget["id"]
    create_rate(client, session, unit="chars", micros=500_000, max_units=10000)
    item = quote_item(unit="chars", quantity=101)
    url = f"/api/v1/budgets/{budget_id}/holds"

    first = client.post(url, headers={**headers, "Idempotency-Key": "n06-attempt-1"}, json=reserve_body(item, "n06-attempt-1", "N06"))
    assert first.status_code == 201, first.text
    first_body = first.json()
    assert first_body["replayed"] is False
    assert first_body["hold"]["reserved_fen"] == 51  # 101 * 0.5 fen = 50.5 -> 51 fen
    assert first_body["budget"]["reserved_fen"] == 51
    assert first_body["budget"]["remaining_fen"] == 949
    assert first_body["hold"]["pricing_snapshot"]["unit_price_micros_fen"] == 500_000

    replay = client.post(url, headers={**headers, "Idempotency-Key": "n06-attempt-1"}, json=reserve_body(item, "n06-attempt-1", "N06"))
    assert replay.status_code == 201
    assert replay.json()["replayed"] is True
    assert replay.json()["hold"]["id"] == first_body["hold"]["id"]
    assert replay.json()["budget"]["reserved_fen"] == 51

    conflict = client.post(url, headers=headers, json=reserve_body(quote_item(unit="chars", quantity=102), "n06-attempt-1", "N06"))
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "idempotency_conflict"

    second = client.post(url, headers=headers, json=reserve_body(quote_item(unit="chars", quantity=10), "n06-attempt-2", "N06", attempt_no=2))
    assert second.status_code == 201
    assert second.json()["hold"]["reserved_fen"] == 5
    assert second.json()["budget"]["reserved_fen"] == 56
    second_hold_id = second.json()["hold"]["id"]

    settle = client.post(
        f"/api/v1/budgets/{budget_id}/holds/{first_body['hold']['id']}/settle",
        headers=headers,
        json={"actual_units": 60, "provider_receipt_id": "receipt-1"},
    )
    assert settle.status_code == 200, settle.text
    settled = settle.json()
    assert settled["hold"]["status"] == "settled"
    assert settled["budget"]["spent_fen"] == 30  # 60 * 0.5 fen
    assert settled["budget"]["reserved_fen"] == 5
    assert settled["budget"]["remaining_fen"] == 965

    settle_replay = client.post(
        f"/api/v1/budgets/{budget_id}/holds/{first_body['hold']['id']}/settle",
        headers=headers,
        json={"actual_units": 60, "provider_receipt_id": "receipt-1"},
    )
    assert settle_replay.status_code == 200
    assert settle_replay.json()["replayed"] is True

    released = client.post(f"/api/v1/budgets/{budget_id}/holds/{second_hold_id}/release", headers=headers)
    assert released.status_code == 200
    assert released.json()["hold"]["status"] == "released"
    assert released.json()["budget"]["reserved_fen"] == 0
    assert released.json()["budget"]["spent_fen"] == 30
    assert released.json()["budget"]["remaining_fen"] == 970

    ledger = client.get(f"/api/v1/budgets/{budget_id}/ledger?limit=200", headers=headers)
    assert ledger.status_code == 200
    entries = ledger.json()["items"]
    assert ledger.json()["total_charge_fen"] == 30
    assert sum(item["actual_fen"] for item in entries if item["entry_kind"] == "charge") == 30
    assert {item["entry_kind"] for item in entries} == {"charge", "release"}
    charge = next(item for item in entries if item["entry_kind"] == "charge")
    assert charge["quantity"] == 60 and charge["actual_fen"] == 30 and charge["estimated_fen"] == 51
    release_for_charge = [item for item in entries if item["entry_kind"] == "release" and item["hold_id"] == first_body["hold"]["id"]]
    assert len(release_for_charge) == 1 and release_for_charge[0]["estimated_fen"] == 21

    by_stage = client.get(f"/api/v1/budgets/{budget_id}/ledger?stage_key=N06&attempt_no=2", headers=headers).json()
    assert by_stage["total"] == 1
    assert by_stage["items"][0]["hold_id"] == second_hold_id
    by_provider = client.get(f"/api/v1/budgets/{budget_id}/ledger?provider=fixture", headers=headers).json()
    assert by_provider["total"] == 3
    assert client.delete(f"/api/v1/budgets/{budget_id}/ledger", headers=headers).status_code == 405

    replay_settled = client.post(url, headers=headers, json=reserve_body(item, "n06-attempt-1", "N06"))
    assert replay_settled.status_code == 201
    assert replay_settled.json()["replayed"] is True
    assert replay_settled.json()["budget"]["reserved_fen"] == 0
    assert replay_settled.json()["budget"]["spent_fen"] == 30


def test_uncertain_keeps_exposure_blocks_retry_overspend_and_reconciles(client: TestClient, register) -> None:
    session = register()
    headers = auth_header(session)
    budget = create_budget(client, session)
    budget_id = budget["id"]
    create_rate(client, session, unit="chars", micros=1_000_000)
    first = client.post(
        f"/api/v1/budgets/{budget_id}/holds",
        headers=headers,
        json=reserve_body(quote_item(unit="chars", quantity=400), "uncertain-1", "N06"),
    ).json()
    hold_id = first["hold"]["id"]
    uncertain = client.post(f"/api/v1/budgets/{budget_id}/holds/{hold_id}/mark-uncertain", headers=headers)
    assert uncertain.status_code == 200
    assert uncertain.json()["budget"]["reserved_fen"] == 0
    assert uncertain.json()["budget"]["uncertain_fen"] == 400
    assert uncertain.json()["budget"]["remaining_fen"] == 600
    assert uncertain.json()["hold"]["status"] == "uncertain"

    retry_too_large = client.post(
        f"/api/v1/budgets/{budget_id}/holds",
        headers=headers,
        json=reserve_body(quote_item(unit="chars", quantity=700), "retry-2", "N06", attempt_no=2),
    )
    assert retry_too_large.status_code == 409
    assert retry_too_large.json()["error"]["code"] == "budget_exceeded"
    assert retry_too_large.json()["error"]["details"]["shortfall_fen"] == 100

    retry = client.post(
        f"/api/v1/budgets/{budget_id}/holds",
        headers=headers,
        json=reserve_body(quote_item(unit="chars", quantity=500), "retry-3", "N06", attempt_no=3),
    )
    assert retry.status_code == 201
    assert retry.json()["budget"]["reserved_fen"] == 500
    assert retry.json()["budget"]["uncertain_fen"] == 400
    assert retry.json()["budget"]["remaining_fen"] == 100

    reconciled = client.post(
        f"/api/v1/budgets/{budget_id}/holds/{hold_id}/settle",
        headers=headers,
        json={"actual_units": 100, "provider_receipt_id": "late-receipt"},
    )
    assert reconciled.status_code == 200
    assert reconciled.json()["budget"]["uncertain_fen"] == 0
    assert reconciled.json()["budget"]["spent_fen"] == 100
    assert reconciled.json()["budget"]["reserved_fen"] == 500
    assert reconciled.json()["budget"]["remaining_fen"] == 400
    assert reconciled.json()["hold"]["status"] == "settled"

    release = client.post(
        f"/api/v1/budgets/{budget_id}/holds/{retry.json()['hold']['id']}/release", headers=headers
    )
    assert release.status_code == 200
    assert release.json()["budget"] == {
        **release.json()["budget"],
        "spent_fen": 100,
        "reserved_fen": 0,
        "uncertain_fen": 0,
        "remaining_fen": 900,
        "status": "active",
    }


def test_billing_exception_blocks_video_and_overage_never_breaks_hard_cap(client: TestClient, register) -> None:
    session = register()
    headers = auth_header(session)
    create_rate(client, session, unit="chars", micros=1_000_000)
    first_budget = create_budget(client, session)
    url = f"/api/v1/budgets/{first_budget['id']}/holds"
    first_hold = client.post(url, headers=headers, json=reserve_body(quote_item(unit="chars", quantity=10), "exception-1", "N06")).json()["hold"]
    exception = client.post(
        f"/api/v1/budgets/{first_budget['id']}/holds/{first_hold['id']}/settle",
        headers=headers,
        json={"actual_units": 20, "provider_receipt_id": "over-reservation"},
    )
    assert exception.status_code == 200
    body = exception.json()
    assert body["hold"]["status"] == "exception"
    assert body["budget"]["billing_exception"] is True
    assert body["budget"]["status"] == "budget_blocked"
    assert body["budget"]["spent_fen"] == 20
    assert body["budget"]["overage_fen"] == 0
    blocked = client.post(url, headers=headers, json=reserve_body(quote_item(unit="chars", quantity=1), "exception-next", "N07"))
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "budget_blocked"
    ledger = client.get(f"/api/v1/budgets/{first_budget['id']}/ledger", headers=headers).json()
    assert any(item["entry_kind"] == "error" and item["actual_fen"] == 20 for item in ledger["items"])
    assert ledger["total_charge_fen"] == 20

    second_budget = create_budget(client, session)
    second_url = f"/api/v1/budgets/{second_budget['id']}/holds"
    second_hold = client.post(second_url, headers=headers, json=reserve_body(quote_item(unit="chars", quantity=10), "hard-overage", "N09")).json()["hold"]
    over = client.post(
        f"/api/v1/budgets/{second_budget['id']}/holds/{second_hold['id']}/settle",
        headers=headers,
        json={"actual_units": 1500, "provider_receipt_id": "provider-bill-anomaly"},
    )
    assert over.status_code == 200
    over_body = over.json()
    assert over_body["budget"]["spent_fen"] == 1000
    assert over_body["budget"]["overage_fen"] == 500
    assert over_body["budget"]["total_billed_fen"] == 1500
    assert over_body["budget"]["reserved_fen"] == 0
    assert over_body["budget"]["remaining_fen"] == 0
    assert over_body["budget"]["status"] == "budget_blocked"
    assert over_body["budget"]["spent_fen"] + over_body["budget"]["reserved_fen"] + over_body["budget"]["uncertain_fen"] <= 1000
    assert over_body["hold"]["status"] == "exception"
    again = client.post(second_url, headers=headers, json=reserve_body(quote_item(unit="chars", quantity=1), "after-overage", "N09"))
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "budget_blocked"


def test_twenty_concurrent_reservations_serialize_below_1000_fen(client: TestClient, register) -> None:
    session = register()
    principal = principal_of(session)
    budget = create_budget(client, session)
    create_rate(client, session, unit="chars", micros=1_000_000, max_units=10000)
    item = quote_item(unit="chars", quantity=100)
    start = threading.Barrier(20)

    def attempt(index: int) -> str:
        start.wait()
        try:
            result = budget_service.reserve(
                principal,
                budget["id"],
                ReserveCommand(
                    item=item,
                    idempotency_key=f"concurrent-{index}",
                    stage_key="N06",
                    attempt_no=index + 1,
                    workflow_run_id="run-concurrent",
                    task_id=f"task-{index}",
                ),
            )
            return "ok" if not result["replayed"] else "replayed"
        except BudgetExceededError:
            return "exceeded"

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(attempt, range(20)))
    assert results.count("ok") == 10, results
    assert results.count("exceeded") == 10, results

    headers = auth_header(session)
    final = client.get(f"/api/v1/budgets/{budget['id']}", headers=headers).json()
    assert final["spent_fen"] == 0
    assert final["reserved_fen"] == 1000
    assert final["uncertain_fen"] == 0
    assert final["remaining_fen"] == 0
    assert final["status"] == "exhausted"
    ledger = client.get(f"/api/v1/budgets/{budget['id']}/ledger", headers=headers).json()
    assert ledger["total"] == 0  # no provider call has settled, reservations are not spend

    # Replaying a winning key after exhaustion returns the original hold without an extra deduction.
    winner = next(i for i in range(20) if results[i] == "ok")
    replay_payload = reserve_body(item, f"concurrent-{winner}", "N06", attempt_no=winner + 1)
    replay_payload["workflow_run_id"] = "run-concurrent"
    replay_payload["task_id"] = f"task-{winner}"
    replay = client.post(
        f"/api/v1/budgets/{budget['id']}/holds",
        headers=headers,
        json=replay_payload,
    )
    assert replay.status_code == 201
    assert replay.json()["replayed"] is True
    assert replay.json()["budget"]["reserved_fen"] == 1000
    summary = client.get("/api/v1/budgets", headers=headers).json()
    assert summary["total"] == 1
    assert summary["aggregate"]["budget_count"] == 1
    assert summary["aggregate"]["remaining_fen"] == 0


def test_database_hard_cap_role_isolation_and_no_limit_raise_endpoint(client: TestClient, register) -> None:
    owner = register(tenant_name="权限租户")
    budget = create_budget(client, owner)
    tenant_id = owner["active_tenant_id"]
    with psycopg.connect(APP_DSN) as conn:
        conn.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute("UPDATE video_budgets SET limit_fen = 1001 WHERE id = %s", (budget["id"],))
        conn.rollback()
        conn.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                "UPDATE video_budgets SET spent_fen = 900, reserved_fen = 101 WHERE id = %s",
                (budget["id"],),
            )
        conn.rollback()

    headers = auth_header(owner)
    no_patch = client.patch(f"/api/v1/budgets/{budget['id']}", headers=headers, json={"limit_fen": 1001})
    assert no_patch.status_code == 405
    assert client.put(f"/api/v1/budgets/{budget['id']}", headers=headers, json={"limit_fen": 1001}).status_code == 405
    paths = client.get("/openapi.json").json()["paths"]
    assert list(paths["/api/v1/budgets/{budget_id}"].keys()) == ["get"]

    invite = client.post(
        "/api/v1/invitations",
        headers=headers,
        json={"email": f"member-{uuid.uuid4().hex[:8]}@example.com", "role": "creator"},
    )
    assert invite.status_code == 201
    member_email = invite.json()["email"]
    member = register(email=member_email, tenant_name="独立租户")
    accepted = client.post(
        "/api/v1/invitations/accept", headers=auth_header(member), json={"token": invite.json()["token"]}
    )
    assert accepted.status_code == 200
    member_joined = accepted.json()
    member_headers = auth_header(member_joined)
    own_budget = create_budget(client, member_joined, video_id=f"member-budget-{uuid.uuid4().hex[:6]}")
    create_rate(client, owner, unit="chars", micros=1_000_000)
    # Rates are tenant-owned, so the creator can reserve against the same tenant's published rate.
    reserve = client.post(
        f"/api/v1/budgets/{own_budget['id']}/holds",
        headers=member_headers,
        json=reserve_body(quote_item(unit="chars", quantity=10), "member-own"),
    )
    assert reserve.status_code == 201
    assert client.get(f"/api/v1/budgets/{budget['id']}", headers=member_headers).status_code == 404
    assert client.post(f"/api/v1/budgets/{budget['id']}/quote", headers=member_headers, json={"items": [{"provider": "fixture", "model": "fixture-text", "capability": "llm", "unit": "chars", "quantity": 1}]}).status_code == 404
    forbidden_settle = client.post(
        f"/api/v1/budgets/{own_budget['id']}/holds/{reserve.json()['hold']['id']}/settle",
        headers=member_headers,
        json={"actual_units": 10},
    )
    assert forbidden_settle.status_code == 403
    member_list = client.get("/api/v1/budgets", headers=member_headers).json()
    assert member_list["total"] == 1
    assert member_list["items"][0]["id"] == own_budget["id"]
    owner_view = client.get(f"/api/v1/budgets/{own_budget['id']}", headers=headers)
    assert owner_view.status_code == 200


def test_invoker_authorizes_success_timeout_rejection_expiry_and_idempotent_skip(client: TestClient, register) -> None:
    session = register()
    principal = principal_of(session)
    create_rate(client, session, unit="chars", micros=500_000, max_units=10000)
    invoker = BudgetedProviderInvoker(budget_service)

    success_budget = create_budget(client, session)
    success_adapter = SpyAdapter(ProviderReceipt(actual_units=40, provider_receipt_id="ok-1"))
    success = invoker.invoke(
        principal,
        success_budget["id"],
        quote_item(unit="chars", quantity=100),
        idempotency_key="invoke-success",
        stage_key="N06",
        attempt_no=1,
        request={"text": "fixture"},
        adapter=success_adapter,
    )
    assert success.status == "settled"
    assert success.adapter_called is True
    assert len(success_adapter.calls) == 1
    assert success.budget["spent_fen"] == 20
    assert success.budget["reserved_fen"] == 0
    skipped = invoker.invoke(
        principal,
        success_budget["id"],
        quote_item(unit="chars", quantity=100),
        idempotency_key="invoke-success",
        stage_key="N06",
        attempt_no=1,
        request={"text": "fixture"},
        adapter=success_adapter,
    )
    assert skipped.status == "skipped_settled"
    assert skipped.adapter_called is False
    assert len(success_adapter.calls) == 1

    timeout_budget = create_budget(client, session)
    timeout_adapter = SpyAdapter(error=ProviderTimeout("no receipt"))
    timed_out = invoker.invoke(
        principal,
        timeout_budget["id"],
        quote_item(unit="chars", quantity=100),
        idempotency_key="invoke-timeout",
        stage_key="N06",
        attempt_no=1,
        request={},
        adapter=timeout_adapter,
    )
    assert timed_out.status == "uncertain"
    assert timed_out.budget["uncertain_fen"] == 50
    assert timed_out.budget["reserved_fen"] == 0
    assert len(timeout_adapter.calls) == 1
    timeout_replay = invoker.invoke(
        principal,
        timeout_budget["id"],
        quote_item(unit="chars", quantity=100),
        idempotency_key="invoke-timeout",
        stage_key="N06",
        attempt_no=1,
        request={},
        adapter=timeout_adapter,
    )
    assert timeout_replay.status == "skipped_uncertain"
    assert len(timeout_adapter.calls) == 1

    reject_budget = create_budget(client, session)
    reject_adapter = SpyAdapter(error=ProviderRejectedUnbilled("moderation rejected"))
    rejected = invoker.invoke(
        principal,
        reject_budget["id"],
        quote_item(unit="chars", quantity=50),
        idempotency_key="invoke-rejected",
        stage_key="N04",
        attempt_no=1,
        request={},
        adapter=reject_adapter,
    )
    assert rejected.status == "released"
    assert rejected.budget["reserved_fen"] == 0
    assert rejected.budget["spent_fen"] == 0
    assert len(reject_adapter.calls) == 1

    expired_budget = create_budget(client, session)
    initial = invoker.budget.reserve(
        principal,
        expired_budget["id"],
        ReserveCommand(
            item=quote_item(unit="chars", quantity=50),
            idempotency_key="invoke-expired",
            stage_key="N04",
            attempt_no=1,
        ),
    )
    with psycopg.connect(OWNER_DSN) as conn:
        conn.execute(
            "UPDATE budget_holds SET expires_at = now() - interval '1 minute' WHERE id = %s",
            (initial["hold"]["id"],),
        )
        conn.commit()
    expired_adapter = SpyAdapter()
    expired = invoker.invoke(
        principal,
        expired_budget["id"],
        quote_item(unit="chars", quantity=50),
        idempotency_key="invoke-expired",
        stage_key="N04",
        attempt_no=1,
        request={},
        adapter=expired_adapter,
    )
    assert expired.status == "uncertain"
    assert expired.adapter_called is False
    assert expired_adapter.calls == []
    assert expired.budget["uncertain_fen"] == 25
    assert expired.budget["reserved_fen"] == 0


def test_outbox_worker_claims_once_with_tenant_scope(client: TestClient, register) -> None:
    tenant_a = register(tenant_name="Outbox A")
    tenant_b = register(tenant_name="Outbox B")
    create_budget(client, tenant_a)
    create_budget(client, tenant_b)
    publisher = InMemoryPublisher()
    worker = OutboxWorker(publisher, max_attempts=3)
    processed_a = worker.run_once(tenant_a["active_tenant_id"])
    assert len(processed_a) >= 1
    assert publisher.events
    assert {event.tenant_id for event in publisher.events} == {tenant_a["active_tenant_id"]}
    assert {event.event_type for event in publisher.events} == {"VideoBudgetCreated"}
    assert worker.run_once(tenant_a["active_tenant_id"]) == []
    processed_b = worker.run_once(tenant_b["active_tenant_id"])
    assert len(processed_b) == 1
    assert all(event.tenant_id == tenant_b["active_tenant_id"] for event in publisher.events[1:])
    with psycopg.connect(OWNER_DSN) as conn:
        rows = conn.execute(
            "SELECT tenant_id::text, published_at IS NOT NULL FROM outbox_events WHERE tenant_id = ANY(%s)",
            ([tenant_a["active_tenant_id"], tenant_b["active_tenant_id"]],),
        ).fetchall()
        assert rows and all(row[1] for row in rows)
