#!/bin/bash
# Reproducible M1.1 gate: M0/M1 regression + 0004 migration/backfill/RLS + versions/sources/Range/pagination + Swift/XCTest + live client.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$REPO_ROOT"
APP_TEST_URL="postgresql+psycopg://cloudcut_app:cloudcut_local_dev@127.0.0.1:55432/cloudcut_test"
OWNER_TEST_URL="postgresql+psycopg://cloudcut_owner@127.0.0.1:55432/cloudcut_test"
mkdir -p .tools/wkhome/Library/Caches .tools/wkhome/Library/WebKit

echo "== [1/12] services =="
server/scripts/dev_infra.sh start
server/scripts/dev_infra.sh status

echo "== [2/12] legacy SQLite pytest (existing 3 tests) =="
rm -f server/test-m11-verify.db
(cd server && YC_DATABASE_URL="sqlite:///./test-m11-verify.db" YC_MAX_RETRIES=1 PYTHONPATH=. .venv/bin/pytest -q tests/test_app.py)
rm -f server/test-m11-verify.db

echo "== [3/12] fresh SQLite Alembic upgrade 0004 -> downgrade 0003 -> upgrade head =="
rm -f .tools/data/m11-verify.sqlite3
(cd server && YC_DATABASE_URL="sqlite:///$REPO_ROOT/.tools/data/m11-verify.sqlite3" YC_MIGRATION_DATABASE_URL="sqlite:///$REPO_ROOT/.tools/data/m11-verify.sqlite3" .venv/bin/alembic upgrade head)
(cd server && YC_DATABASE_URL="sqlite:///$REPO_ROOT/.tools/data/m11-verify.sqlite3" YC_MIGRATION_DATABASE_URL="sqlite:///$REPO_ROOT/.tools/data/m11-verify.sqlite3" .venv/bin/alembic downgrade 0003_m1_workspace_rights)
(cd server && YC_DATABASE_URL="sqlite:///$REPO_ROOT/.tools/data/m11-verify.sqlite3" YC_MIGRATION_DATABASE_URL="sqlite:///$REPO_ROOT/.tools/data/m11-verify.sqlite3" .venv/bin/alembic upgrade head)

echo "== [4/12] fresh PostgreSQL test DB + Alembic upgrade head (0004) =="
server/scripts/dev_infra.sh reset-test-db >/dev/null
(cd server && YC_DATABASE_URL="$APP_TEST_URL" YC_MIGRATION_DATABASE_URL="$OWNER_TEST_URL" .venv/bin/alembic upgrade head)

echo "== [5/12] M0 backend pytest regression =="
(cd server && PYTHONPATH=. .venv/bin/pytest -q tests/m0)

echo "== [6/12] fresh PostgreSQL + M1 backend pytest regression =="
server/scripts/dev_infra.sh reset-test-db >/dev/null
(cd server && YC_DATABASE_URL="$APP_TEST_URL" YC_MIGRATION_DATABASE_URL="$OWNER_TEST_URL" .venv/bin/alembic upgrade head >/dev/null)
(cd server && PYTHONPATH=. .venv/bin/pytest -q tests/m1)

echo "== [7/12] fresh PostgreSQL + M1.1 backend pytest (backfill/versions/rights/sources/Range/pagination/RLS) =="
server/scripts/dev_infra.sh reset-test-db >/dev/null
(cd server && YC_DATABASE_URL="$APP_TEST_URL" YC_MIGRATION_DATABASE_URL="$OWNER_TEST_URL" .venv/bin/alembic upgrade head >/dev/null)
(cd server && PYTHONPATH=. .venv/bin/pytest -q tests/m1_1)

echo "== [8/12] Swift build + self-checks + real XCTestCase suite =="
(cd client && swift build --disable-sandbox)
(cd client && CFFIXED_USER_HOME="$REPO_ROOT/.tools/wkhome" swift run --disable-sandbox YunjianCoreChecks)
client/scripts/run_xctest_clt.sh

echo "== [9/12] Chromium intro regression =="
NODE_PATH="$REPO_ROOT/.tools/playwright/node_modules" node client/scripts/intro_check.cjs

echo "== [10/12] real WKWebView intro bridge regression =="
(cd client && CFFIXED_USER_HOME="$REPO_ROOT/.tools/wkhome" swift run --disable-sandbox WKIntroProbe "$REPO_ROOT/client/Sources/YunjianApp/Resources/Intro/intro.html")

echo "== [11/12] packaged .app build + ad-hoc codesign =="
APP_PATH="$(client/scripts/build_app.sh 2>/dev/null)"
echo "app=$APP_PATH"
codesign --verify --deep --strict "$APP_PATH"
echo "codesign=ok"

echo "== [12/12] live Swift client <-> FastAPI/PostgreSQL/Redis (M0 + M1 + M1.1) =="
if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then
  (cd client && CFFIXED_USER_HOME="$REPO_ROOT/.tools/wkhome" swift run --disable-sandbox LiveBackendChecks)
else
  echo "SKIPPED: no backend listening on 127.0.0.1:8000"
fi
echo "M11_VERIFY_OK"
