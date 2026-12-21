from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
SERVER = ROOT / "server"


def alembic(db_path: Path, *args: str) -> None:
    env = os.environ.copy()
    env["YC_DATABASE_URL"] = f"sqlite:///{db_path}"
    env["YC_MIGRATION_DATABASE_URL"] = f"sqlite:///{db_path}"
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", *args], cwd=SERVER, env=env,
        capture_output=True, text=True, check=False,
    )
    assert completed.returncode == 0, completed.stdout + "\n" + completed.stderr


def test_m0004_backfills_existing_m1_assets_and_version_bound_grants(tmp_path: Path) -> None:
    db_path = tmp_path / "m11-backfill.sqlite3"
    alembic(db_path, "upgrade", "0003_m1_workspace_rights")
    digest = hashlib.sha256(b"legacy-image").hexdigest()
    object_key = f"tenants/tenant-old-1/assets/{digest[:2]}/{digest}.png"
    now = "2026-12-21 10:00:00.000000"
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "INSERT INTO workspace_assets (id, tenant_id, project_id, video_id, name, original_filename, "
            "media_type, kind, size_bytes, sha256, object_key, media_metadata, status, source, created_by, "
            "archived_by, archived_at, created_at, updated_at, version) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("asset-old-1", "tenant-old-1", "project-old-1", None, "旧图片", "legacy.png",
             "image/png", "image", 123, digest, object_key, json.dumps({"width": 64, "height": 48}),
             "active", "local_upload", "user-old-1", None, None, now, now, 3),
        )
        conn.execute(
            "INSERT INTO authorization_grants (id, tenant_id, asset_id, subject_type, subject_name, scopes, "
            "valid_from, valid_until, evidence_ref, notes, status, granted_by, revoked_by, revoked_at, "
            "revoke_reason, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("grant-old-1", "tenant-old-1", "asset-old-1", "person", "旧授权主体",
             json.dumps(["edit", "commercial_use"]), "2026-12-01T00:00:00+00:00", None,
             "vault://legacy/consent.pdf", "M1 旧授权", "active", "user-old-1", None, None, None, now, now),
        )
        conn.execute(
            "INSERT INTO authorization_grants (id, tenant_id, asset_id, subject_type, subject_name, scopes, "
            "valid_from, valid_until, evidence_ref, notes, status, granted_by, revoked_by, revoked_at, "
            "revoke_reason, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("grant-old-2", "tenant-old-1", "asset-old-1", "voice", "旧撤销主体",
             json.dumps(["publish"]), "2026-12-01T00:00:00+00:00", None,
             "vault://legacy/revoked.pdf", "历史撤销记录", "revoked", "user-old-1", "user-old-1", now, "到期", now, now),
        )
    alembic(db_path, "upgrade", "head")
    with sqlite3.connect(db_path) as conn:
        asset = conn.execute(
            "SELECT current_version_id, sha256, version FROM workspace_assets WHERE id='asset-old-1'"
        ).fetchone()
        assert asset[0] and asset[1] == digest and asset[2] == 3
        versions = conn.execute(
            "SELECT id, version_number, name, original_filename, kind, size_bytes, sha256, object_key, "
            "media_metadata, created_by, created_at FROM workspace_asset_versions WHERE asset_id='asset-old-1'"
        ).fetchall()
        assert len(versions) == 1
        version = versions[0]
        assert version[0] == asset[0] and version[1] == 1 and version[2] == "旧图片"
        assert version[3] == "legacy.png" and version[4] == "image" and version[5] == 123
        assert version[6] == digest and version[7] == object_key and json.loads(version[8]) == {"width": 64, "height": 48}
        assert version[9] == "user-old-1" and version[10].startswith("2026-12-21")
        grants = conn.execute(
            "SELECT id, asset_version_id, status, notes FROM authorization_grants ORDER BY id"
        ).fetchall()
        assert grants == [("grant-old-1", asset[0], "active", "M1 旧授权"), ("grant-old-2", asset[0], "revoked", "历史撤销记录")]
        grant_fks = {row[3] for row in conn.execute("PRAGMA foreign_key_list(authorization_grants)")}
        assert "asset_version_id" in grant_fks
        version_fks = {row[3] for row in conn.execute("PRAGMA foreign_key_list(workspace_asset_versions)")}
        assert {"asset_id", "tenant_id", "created_by"} <= version_fks
        assert conn.execute("SELECT count(*) FROM video_sources").fetchone()[0] == 0

    alembic(db_path, "downgrade", "0003_m1_workspace_rights")
    with sqlite3.connect(db_path) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(authorization_grants)")}
        assert "asset_version_id" not in columns
        asset_columns = {row[1] for row in conn.execute("PRAGMA table_info(workspace_assets)")}
        assert "current_version_id" not in asset_columns
        assert conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='workspace_asset_versions'").fetchone() is None
        assert conn.execute("SELECT count(*) FROM workspace_assets").fetchone()[0] == 1
        assert conn.execute("SELECT count(*) FROM authorization_grants").fetchone()[0] == 2

    # Re-upgrade a downgraded database containing old rows: migration is repeatable without data loss.
    alembic(db_path, "upgrade", "head")
    with sqlite3.connect(db_path) as conn:
        assert conn.execute("SELECT count(*) FROM workspace_asset_versions").fetchone()[0] == 1
        assert conn.execute("SELECT count(*) FROM authorization_grants WHERE asset_version_id IS NOT NULL").fetchone()[0] == 2
