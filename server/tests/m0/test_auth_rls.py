from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import jwt
import psycopg
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.platform.cache import get_redis_infrastructure
from conftest import OWNER_DB_URL, TEST_DB_URL, auth_header

APP_DSN = "postgresql://cloudcut_app:cloudcut_local_dev@127.0.0.1:55432/cloudcut_test"
OWNER_DSN = "postgresql://cloudcut_owner@127.0.0.1:55432/cloudcut_test"


def unique_email(prefix: str = "auth") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"


def test_register_me_refresh_rotation_logout_and_expired_access(client: TestClient, register) -> None:
    email = unique_email("lifecycle")
    session = register(email=email, password="LifecyclePass!2026")
    assert session["role"] == "owner"
    assert session["tenant"]["default_video_limit_fen"] == 1000
    assert len(session["memberships"]) == 1
    assert session["token_type"] == "bearer"

    me = client.get("/api/v1/auth/me", headers=auth_header(session))
    assert me.status_code == 200
    assert me.json()["user"]["email"] == email
    assert me.json()["tenant"]["id"] == session["active_tenant_id"]

    login = client.post("/api/v1/auth/login", json={"email": email.upper(), "password": "LifecyclePass!2026"})
    assert login.status_code == 200
    first_refresh = login.json()["refresh_token"]
    rotated = client.post("/api/v1/auth/refresh", json={"refresh_token": first_refresh})
    assert rotated.status_code == 200, rotated.text
    second_refresh = rotated.json()["refresh_token"]
    assert second_refresh != first_refresh

    replay = client.post("/api/v1/auth/refresh", json={"refresh_token": first_refresh})
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "invalid_token"
    assert replay.json()["error"]["request_id"]

    logged_out = client.post("/api/v1/auth/logout", json={"refresh_token": second_refresh})
    assert logged_out.status_code == 204
    after_logout = client.post("/api/v1/auth/refresh", json={"refresh_token": second_refresh})
    assert after_logout.status_code == 401

    settings = get_settings()
    expired = jwt.encode(
        {
            "sub": session["user"]["id"],
            "email": email,
            "tenant_id": session["active_tenant_id"],
            "membership_id": session["membership_id"],
            "role": "owner",
            "type": "access",
            "iss": settings.jwt_issuer,
            "iat": int((datetime.now(timezone.utc) - timedelta(hours=2)).timestamp()),
            "exp": int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp()),
        },
        settings.jwt_secret,
        algorithm="HS256",
    )
    expired_response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert expired_response.status_code == 401
    assert expired_response.json()["error"]["code"] == "token_expired"
    missing = client.get("/api/v1/auth/me")
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "authentication_required"


def test_login_rate_limit_returns_structured_429(client: TestClient) -> None:
    settings = get_settings()
    original = settings.auth_rate_limit_attempts
    settings.auth_rate_limit_attempts = 3
    try:
        email = unique_email("ratelimit")
        for _ in range(3):
            response = client.post("/api/v1/auth/login", json={"email": email, "password": "wrong-password"})
            assert response.status_code == 401
        limited = client.post("/api/v1/auth/login", json={"email": email, "password": "wrong-password"})
        assert limited.status_code == 429
        assert limited.json()["error"]["code"] == "rate_limited"
        assert limited.json()["error"]["details"]["retry_after_seconds"] >= 1
    finally:
        settings.auth_rate_limit_attempts = original

    cache = get_redis_infrastructure()
    key = f"probe-{uuid.uuid4().hex}"
    cache.cache_set(key, "cached-value", 10)
    assert cache.cache_get(key) == "cached-value"
    cache.cache_delete(key)
    assert cache.cache_get(key) is None


def test_invitation_accept_tenant_switch_rbac_and_tenant_limit(client: TestClient, register) -> None:
    owner_a = register(tenant_name="甲租户")
    member_b = register(tenant_name="乙租户")
    outsider = register(tenant_name="丙租户")
    headers_a = auth_header(owner_a)

    invited = client.post(
        "/api/v1/invitations",
        headers=headers_a,
        json={"email": member_b["user"]["email"], "role": "creator"},
    )
    assert invited.status_code == 201, invited.text
    token = invited.json()["token"]
    invitation_id = invited.json()["id"]

    listed = client.get("/api/v1/invitations", headers=headers_a)
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert "token" not in listed.json()["items"][0]

    # A wrong-email account cannot redeem another person's invitation.
    wrong = client.post("/api/v1/invitations/accept", headers=auth_header(outsider), json={"token": token})
    assert wrong.status_code == 403
    assert wrong.json()["error"]["code"] == "invitation_email_mismatch"

    accepted = client.post("/api/v1/invitations/accept", headers=auth_header(member_b), json={"token": token})
    assert accepted.status_code == 200, accepted.text
    joined = accepted.json()
    assert joined["active_tenant_id"] == owner_a["active_tenant_id"]
    assert joined["role"] == "creator"
    assert {item["tenant_id"] for item in joined["memberships"]} == {
        owner_a["active_tenant_id"],
        member_b["active_tenant_id"],
    }
    reused = client.post("/api/v1/invitations/accept", headers=auth_header(member_b), json={"token": token})
    assert reused.status_code == 404

    creator_headers = auth_header(joined)
    forbidden_invite = client.post(
        "/api/v1/invitations", headers=creator_headers, json={"email": unique_email("nope"), "role": "creator"}
    )
    assert forbidden_invite.status_code == 403
    forbidden_patch = client.patch(
        "/api/v1/tenants/current", headers=creator_headers, json={"default_video_limit_fen": 500}
    )
    assert forbidden_patch.status_code == 403
    forbidden_rate = client.post(
        "/api/v1/price-rates",
        headers=creator_headers,
        json={
            "provider": "fixture",
            "model": "text",
            "capability": "llm",
            "unit": "tokens",
            "unit_price_micros_fen": 1_000_000,
            "source_url": "https://example.invalid/rate",
            "source_verified_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    assert forbidden_rate.status_code == 403

    switched_back = client.post(
        "/api/v1/auth/switch-tenant",
        headers=creator_headers,
        json={"tenant_id": member_b["active_tenant_id"]},
    )
    assert switched_back.status_code == 200
    assert switched_back.json()["role"] == "owner"
    assert switched_back.json()["active_tenant_id"] == member_b["active_tenant_id"]
    not_member = client.post(
        "/api/v1/auth/switch-tenant",
        headers=creator_headers,
        json={"tenant_id": outsider["active_tenant_id"]},
    )
    assert not_member.status_code == 403
    assert not_member.json()["error"]["code"] == "tenant_not_member"

    lowered = client.patch(
        "/api/v1/tenants/current", headers=headers_a, json={"default_video_limit_fen": 650, "name": "甲租户-改名"}
    )
    assert lowered.status_code == 200
    assert lowered.json()["default_video_limit_fen"] == 650
    raised = client.patch(
        "/api/v1/tenants/current", headers=headers_a, json={"default_video_limit_fen": 1500}
    )
    assert raised.status_code == 422
    assert raised.json()["error"]["code"] == "validation_error"
    low_budget = client.post("/api/v1/budgets", headers=headers_a, json={"video_id": "tenant-lowered-limit"})
    assert low_budget.status_code == 201
    assert low_budget.json()["limit_fen"] == 650

    # Revocation makes a fresh invitation unusable and is idempotent.
    to_revoke = client.post(
        "/api/v1/invitations",
        headers=headers_a,
        json={"email": unique_email("revoked"), "role": "operator"},
    ).json()
    revoked = client.post(f"/api/v1/invitations/{to_revoke['id']}/revoke", headers=headers_a)
    assert revoked.status_code == 200
    assert revoked.json()["revoked_at"] is not None
    again = client.post(f"/api/v1/invitations/{to_revoke['id']}/revoke", headers=headers_a)
    assert again.status_code == 200
    bad_token = client.post(
        "/api/v1/invitations/accept",
        headers=auth_header(outsider),
        json={"token": to_revoke["token"]},
    )
    assert bad_token.status_code == 404
    assert invitation_id


def test_bootstrap_admin_is_idempotent_and_password_never_returned(client: TestClient) -> None:
    from app.contexts.workspace_assets.adapters.identity_service import identity_service

    suffix = uuid.uuid4().hex[:8]
    email = f"bootstrap-{suffix}@example.com"
    args = dict(
        email=email,
        password="BootstrapPass!2026",
        display_name="初始管理员",
        tenant_name="初始工作区",
        tenant_slug=f"init-{suffix}",
    )
    first = identity_service.bootstrap_initial_admin(**args)
    second = identity_service.bootstrap_initial_admin(**args)
    assert first["created"] is True
    assert second["created"] is False
    assert first["tenant_id"] == second["tenant_id"]
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "BootstrapPass!2026"})
    assert login.status_code == 200
    assert "password" not in login.text.lower()
    duplicate = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "BootstrapPass!2026",
            "display_name": "重复",
            "tenant_name": "重复",
        },
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "email_already_registered"


def test_bootstrap_rejects_special_use_local_domain_before_creating_account() -> None:
    """Regression: Pydantic EmailStr rejects .local, so bootstrap must not create an unusable admin."""
    from app.contexts.workspace_assets.adapters.identity_service import identity_service
    from app.shared_kernel.errors import ValidationError

    with pytest.raises(ValidationError) as caught:
        identity_service.bootstrap_initial_admin(
            email="admin@cloudcut.local",
            password="BootstrapPass!2026",
            display_name="无效邮箱管理员",
            tenant_name="不应创建",
            tenant_slug="should-not-exist",
        )
    assert caught.value.code == "validation_error"


def _post_fixture_rate(client: TestClient, headers: dict, model: str) -> dict:
    now = datetime.now(timezone.utc)
    response = client.post(
        "/api/v1/price-rates",
        headers=headers,
        json={
            "provider": "fixture",
            "model": model,
            "capability": "llm",
            "unit": "tokens",
            "pricing_variant": "default",
            "unit_price_micros_fen": 1_000_000,
            "effective_from": (now - timedelta(hours=1)).isoformat(),
            "effective_to": (now + timedelta(hours=1)).isoformat(),
            "max_units": 10000,
            "source_url": "https://example.invalid/test-rate",
            "source_verified_at": now.isoformat(),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _seed_tenant_rows(client: TestClient, session: dict) -> dict:
    headers = auth_header(session)
    rate = _post_fixture_rate(client, headers, f"model-{uuid.uuid4().hex[:6]}")
    budget = client.post(
        "/api/v1/budgets",
        headers=headers,
        json={"video_id": f"rls-{uuid.uuid4().hex[:12]}"},
    )
    assert budget.status_code == 201, budget.text
    budget_id = budget.json()["id"]
    hold = client.post(
        f"/api/v1/budgets/{budget_id}/holds",
        headers=headers,
        json={
            "provider": rate["provider"],
            "model": rate["model"],
            "capability": rate["capability"],
            "unit": rate["unit"],
            "quantity": 25,
            "stage_key": "N04",
            "attempt_no": 1,
            "idempotency_key": f"rls-hold-{uuid.uuid4().hex}",
        },
    )
    assert hold.status_code == 201, hold.text
    hold_id = hold.json()["hold"]["id"]
    settled = client.post(
        f"/api/v1/budgets/{budget_id}/holds/{hold_id}/settle",
        headers=headers,
        json={"actual_units": 10, "provider_receipt_id": "receipt-rls"},
    )
    assert settled.status_code == 200, settled.text
    invitation = client.post(
        "/api/v1/invitations",
        headers=headers,
        json={"email": unique_email("rls-invite"), "role": "creator"},
    )
    assert invitation.status_code == 201
    return {"rate": rate, "budget": budget.json(), "hold": hold.json()["hold"], "invitation": invitation.json()}


def test_postgres_rls_isolates_every_tenant_table_with_real_app_role(client: TestClient, register) -> None:
    tenant_a = register(tenant_name="RLS 甲")
    tenant_b = register(tenant_name="RLS 乙")
    rows_a = _seed_tenant_rows(client, tenant_a)
    rows_b = _seed_tenant_rows(client, tenant_b)
    a_id = tenant_a["active_tenant_id"]
    b_id = tenant_b["active_tenant_id"]
    tables = [
        "tenants",
        "memberships",
        "refresh_tokens",
        "invitations",
        "price_rates",
        "video_budgets",
        "budget_holds",
        "cost_ledger_entries",
        "outbox_events",
    ]
    tenant_column = {table: ("id" if table == "tenants" else "tenant_id") for table in tables}

    with psycopg.connect(APP_DSN) as conn:
        for table in tables:
            count = conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            assert count == 0, f"{table} must be empty without tenant context"
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                "INSERT INTO video_budgets "
                "(id,tenant_id,video_id,created_by,limit_fen,spent_fen,reserved_fen,uncertain_fen,overage_fen,currency,status,billing_exception,version,created_at,updated_at) "
                "VALUES ('noctx','%s','noctx','%s',1000,0,0,0,0,'CNY','active',false,1,now(),now())"
                % (a_id, tenant_a["user"]["id"])
            )
        conn.rollback()

    for own_id, other_id, own_rows, other_rows in (
        (a_id, b_id, rows_a, rows_b),
        (b_id, a_id, rows_b, rows_a),
    ):
        with psycopg.connect(APP_DSN) as conn:
            conn.execute("SELECT set_config('app.tenant_id', %s, true)", (own_id,))
            for table in tables:
                rows = conn.execute(f"SELECT {tenant_column[table]}::text FROM {table}").fetchall()
                assert rows, f"{table} should have current tenant rows"
                assert {row[0] for row in rows} == {own_id}, f"{table} leaked another tenant"
            # Even an explicit other-tenant filter cannot see or mutate the other tenant.
            assert conn.execute(
                "SELECT count(*) FROM video_budgets WHERE tenant_id = %s", (other_id,)
            ).fetchone()[0] == 0
            assert conn.execute(
                "UPDATE video_budgets SET spent_fen = 0 WHERE tenant_id = %s", (other_id,)
            ).rowcount == 0
            assert conn.execute(
                "DELETE FROM video_budgets WHERE tenant_id = %s", (other_id,)
            ).rowcount == 0
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(
                    "INSERT INTO video_budgets "
                    "(id,tenant_id,video_id,created_by,limit_fen,spent_fen,reserved_fen,uncertain_fen,overage_fen,currency,status,billing_exception,version,created_at,updated_at) "
                    "VALUES ('cross-%s','%s','cross-video','%s',1000,0,0,0,0,'CNY','active',false,1,now(),now())"
                    % (uuid.uuid4().hex[:8], other_id, tenant_a["user"]["id"])
                )
            conn.rollback()
            conn.execute("SELECT set_config('app.tenant_id', %s, true)", (own_id,))
            # Ledger immutability: app role has no UPDATE/DELETE grant and trigger rejects owner writes.
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute("UPDATE cost_ledger_entries SET actual_fen = 0")
            conn.rollback()

        # A user without a tenant context can enumerate only their own memberships.
        user_id = tenant_a["user"]["id"] if own_id == a_id else tenant_b["user"]["id"]
        with psycopg.connect(APP_DSN) as conn:
            conn.execute("SELECT set_config('app.tenant_id', '', true)")
            conn.execute("SELECT set_config('app.user_id', %s, true)", (user_id,))
            rows = conn.execute("SELECT user_id::text, tenant_id::text FROM memberships").fetchall()
            assert rows and {row[0] for row in rows} == {user_id}
            assert {row[1] for row in rows} == {own_id}
            visible_tenants = conn.execute("SELECT id::text FROM tenants").fetchall()
            assert visible_tenants == [(own_id,)]

    with psycopg.connect(OWNER_DSN) as conn:
        role = conn.execute(
            "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname='cloudcut_app'"
        ).fetchone()
        assert role == (False, False)
        for table in tables:
            flags = conn.execute(
                "SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname=%s", (table,)
            ).fetchone()
            assert flags == (True, True), f"{table} RLS flags {flags}"
        ledger_id = conn.execute(
            "SELECT id FROM cost_ledger_entries WHERE tenant_id=%s LIMIT 1", (a_id,)
        ).fetchone()[0]
        for statement in (
            "UPDATE cost_ledger_entries SET actual_fen=0 WHERE id=%s",
            "DELETE FROM cost_ledger_entries WHERE id=%s",
        ):
            with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="append-only"):
                conn.execute(statement, (ledger_id,))
            conn.rollback()

    # API-level isolation: tenant B cannot address tenant A's budget, even with the right id.
    cross_get = client.get(f"/api/v1/budgets/{rows_a['budget']['id']}", headers=auth_header(tenant_b))
    assert cross_get.status_code == 404
    cross_ledger = client.get(
        f"/api/v1/budgets/{rows_a['budget']['id']}/ledger", headers=auth_header(tenant_b)
    )
    assert cross_ledger.status_code == 404
    own_get = client.get(f"/api/v1/budgets/{rows_a['budget']['id']}", headers=auth_header(tenant_a))
    assert own_get.status_code == 200
    assert own_get.json()["spent_fen"] == 10
    assert rows_b["budget"]["limit_fen"] == 1000
