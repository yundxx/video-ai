from __future__ import annotations

import os
import uuid
from typing import Any, Dict

import psycopg
import pytest
import redis

TEST_DB_URL = "postgresql+psycopg://cloudcut_app:cloudcut_local_dev@127.0.0.1:55432/cloudcut_test"
OWNER_DB_URL = "postgresql+psycopg://cloudcut_owner@127.0.0.1:55432/cloudcut_test"
REDIS_URL = "redis://127.0.0.1:56379/1"

os.environ["YC_DATABASE_URL"] = TEST_DB_URL
os.environ["YC_MIGRATION_DATABASE_URL"] = OWNER_DB_URL
os.environ["YC_REDIS_URL"] = REDIS_URL
os.environ["YC_REDIS_KEY_PREFIX"] = f"cloudcut-test-{os.getpid()}"
os.environ["YC_ENVIRONMENT"] = "test"
os.environ["YC_JWT_SECRET"] = "m0-integration-test-secret-not-for-deployment-0123456789"
os.environ["YC_AUTO_CREATE_SCHEMA"] = "false"
os.environ["YC_AUTH_RATE_LIMIT_ATTEMPTS"] = "30"
os.environ["YC_AUTH_RATE_LIMIT_WINDOW_SECONDS"] = "60"

from app.config import get_settings  # noqa: E402

get_settings.cache_clear()

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def clean_m0_state() -> None:
    with psycopg.connect("postgresql://cloudcut_owner@127.0.0.1:55432/cloudcut_test", autocommit=True) as conn:
        conn.execute("TRUNCATE TABLE tenants, users RESTART IDENTITY CASCADE")
    redis.Redis.from_url(REDIS_URL, decode_responses=True).flushdb()
    yield


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def register(client: TestClient):
    def _register(
        email: str | None = None,
        tenant_name: str = "测试工作区",
        password: str = "StrongPass!2026",
        display_name: str = "测试用户",
    ) -> Dict[str, Any]:
        actual_email = email or f"user-{uuid.uuid4().hex[:10]}@example.com"
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": actual_email,
                "password": password,
                "display_name": display_name,
                "tenant_name": tenant_name,
            },
        )
        assert response.status_code == 201, response.text
        return response.json()

    return _register


def auth_header(session: Dict[str, Any]) -> Dict[str, str]:
    return {"Authorization": f"Bearer {session['access_token']}"}
