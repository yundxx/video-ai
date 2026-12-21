from __future__ import annotations

import os
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any, Dict

import psycopg
import pytest
import redis

ROOT = Path(__file__).resolve().parents[3]
TEST_DB_URL = "postgresql+psycopg://cloudcut_app:cloudcut_local_dev@127.0.0.1:55432/cloudcut_test"
OWNER_DB_URL = "postgresql+psycopg://cloudcut_owner@127.0.0.1:55432/cloudcut_test"
REDIS_URL = "redis://127.0.0.1:56379/1"
OBJECT_ROOT = ROOT / ".tools" / "data" / "m11-test-objects"
FIXTURE_ROOT = ROOT / ".tools" / "data" / "m1-fixtures"

os.environ["YC_DATABASE_URL"] = TEST_DB_URL
os.environ["YC_MIGRATION_DATABASE_URL"] = OWNER_DB_URL
os.environ["YC_REDIS_URL"] = REDIS_URL
os.environ["YC_REDIS_KEY_PREFIX"] = f"cloudcut-m11-test-{os.getpid()}"
os.environ["YC_ENVIRONMENT"] = "test"
os.environ["YC_JWT_SECRET"] = "m11-integration-test-secret-not-for-deployment-0123456789"
os.environ["YC_AUTO_CREATE_SCHEMA"] = "false"
os.environ["YC_AUTH_RATE_LIMIT_ATTEMPTS"] = "200"
os.environ["YC_AUTH_RATE_LIMIT_WINDOW_SECONDS"] = "60"
os.environ["YC_OBJECT_STORAGE_ROOT"] = str(OBJECT_ROOT)
os.environ["YC_FFMPEG_PATH"] = str(ROOT / ".tools" / "runtime" / "bin" / "ffmpeg")
os.environ["YC_FFPROBE_PATH"] = str(ROOT / ".tools" / "runtime" / "bin" / "ffprobe")
os.environ["YC_MAX_UPLOAD_BYTES"] = str(2 * 1024 * 1024 * 1024)

from app.config import get_settings  # noqa: E402

get_settings.cache_clear()

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def clean_m11_state() -> None:
    with psycopg.connect("postgresql://cloudcut_owner@127.0.0.1:55432/cloudcut_test", autocommit=True) as conn:
        conn.execute("TRUNCATE TABLE tenants, users RESTART IDENTITY CASCADE")
    redis.Redis.from_url(REDIS_URL, decode_responses=True).flushdb()
    if OBJECT_ROOT.exists():
        shutil.rmtree(OBJECT_ROOT)
    OBJECT_ROOT.mkdir(parents=True, exist_ok=True)
    yield


@pytest.fixture(scope="session")
def media_fixtures() -> Dict[str, Path]:
    FIXTURE_ROOT.mkdir(parents=True, exist_ok=True)
    ffmpeg = str(ROOT / ".tools" / "runtime" / "bin" / "ffmpeg")
    fixtures = {
        "image": FIXTURE_ROOT / "image.png",
        "image_red": FIXTURE_ROOT / "image-red.png",
        "audio": FIXTURE_ROOT / "audio.wav",
        "video": FIXTURE_ROOT / "video.mp4",
    }
    if not fixtures["image"].exists():
        subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
             "color=c=skyblue:s=64x48", "-frames:v", "1", "-y", str(fixtures["image"])],
            check=True,
        )
    if not fixtures["image_red"].exists():
        subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
             "color=c=red:s=80x60", "-frames:v", "1", "-y", str(fixtures["image_red"])],
            check=True,
        )
    if not fixtures["audio"].exists():
        subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
             "sine=frequency=440:duration=0.25", "-c:a", "pcm_s16le", "-y", str(fixtures["audio"])],
            check=True,
        )
    if not fixtures["video"].exists():
        subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
             "testsrc=size=64x48:rate=10", "-f", "lavfi", "-i", "sine=frequency=440:duration=0.3",
             "-t", "0.3", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
             "-y", str(fixtures["video"])],
            check=True,
        )
    return fixtures


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def register(client: TestClient):
    def _register(
        email: str | None = None,
        tenant_name: str = "M1.1 测试租户",
        password: str = "StrongPass!2026",
        display_name: str = "M1.1 测试用户",
    ) -> Dict[str, Any]:
        actual_email = email or f"m11-{uuid.uuid4().hex[:10]}@example.com"
        response = client.post(
            "/api/v1/auth/register",
            json={"email": actual_email, "password": password, "display_name": display_name, "tenant_name": tenant_name},
        )
        assert response.status_code == 201, response.text
        return response.json()

    return _register


def auth_header(session: Dict[str, Any]) -> Dict[str, str]:
    return {"Authorization": f"Bearer {session['access_token']}"}


def add_member(client: TestClient, owner: Dict[str, Any], role: str) -> Dict[str, Any]:
    invite = client.post(
        "/api/v1/invitations", headers=auth_header(owner),
        json={"email": f"member-{uuid.uuid4().hex[:10]}@example.com", "role": role},
    )
    assert invite.status_code == 201, invite.text
    session = client.post(
        "/api/v1/auth/register",
        json={"email": invite.json()["email"], "password": "MemberPass!2026",
              "display_name": f"{role} 成员", "tenant_name": "成员独立租户"},
    )
    assert session.status_code == 201, session.text
    joined = client.post(
        "/api/v1/invitations/accept", headers=auth_header(session.json()),
        json={"token": invite.json()["token"]},
    )
    assert joined.status_code == 200, joined.text
    return joined.json()
