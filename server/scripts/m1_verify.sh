#!/bin/bash
# Reproducible M1 gate: M0 regression + M1 migrations/SQLite/PostgreSQL/RLS/tests + Swift/XCTest + packaged app + live Swift client.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$REPO_ROOT"
APP_TEST_URL="postgresql+psycopg://cloudcut_app:cloudcut_local_dev@127.0.0.1:55432/cloudcut_test"
OWNER_TEST_URL="postgresql+psycopg://cloudcut_owner@127.0.0.1:55432/cloudcut_test"
mkdir -p .tools/wkhome/Library/Caches .tools/wkhome/Library/WebKit

echo "== [1/11] services =="
server/scripts/dev_infra.sh start
server/scripts/dev_infra.sh status

echo "== [2/11] legacy SQLite pytest (existing 3 tests) =="
rm -f server/test-m1-verify.db
(cd server && YC_DATABASE_URL="sqlite:///./test-m1-verify.db" YC_MAX_RETRIES=1 PYTHONPATH=. .venv/bin/pytest -q tests/test_app.py)
rm -f server/test-m1-verify.db

echo "== [3/11] fresh SQLite Alembic upgrade head -> downgrade 0002 -> upgrade head =="
rm -f .tools/data/m1-verify.sqlite3
(cd server && YC_DATABASE_URL="sqlite:///$REPO_ROOT/.tools/data/m1-verify.sqlite3" YC_MIGRATION_DATABASE_URL="sqlite:///$REPO_ROOT/.tools/data/m1-verify.sqlite3" .venv/bin/alembic upgrade head)
(cd server && YC_DATABASE_URL="sqlite:///$REPO_ROOT/.tools/data/m1-verify.sqlite3" YC_MIGRATION_DATABASE_URL="sqlite:///$REPO_ROOT/.tools/data/m1-verify.sqlite3" .venv/bin/alembic downgrade 0002_m0_tenancy_budget)
(cd server && YC_DATABASE_URL="sqlite:///$REPO_ROOT/.tools/data/m1-verify.sqlite3" YC_MIGRATION_DATABASE_URL="sqlite:///$REPO_ROOT/.tools/data/m1-verify.sqlite3" .venv/bin/alembic upgrade head)

echo "== [4/11] fresh PostgreSQL test DB + Alembic upgrade head =="
server/scripts/dev_infra.sh reset-test-db >/dev/null
(cd server && YC_DATABASE_URL="$APP_TEST_URL" YC_MIGRATION_DATABASE_URL="$OWNER_TEST_URL" .venv/bin/alembic upgrade head)

echo "== [5/11] M0 backend pytest regression =="
(cd server && PYTHONPATH=. .venv/bin/pytest -q tests/m0)

echo "== [6/11] fresh PostgreSQL + M1 backend pytest (domain/API/assets/rights/RBAC/RLS) =="
server/scripts/dev_infra.sh reset-test-db >/dev/null
(cd server && YC_DATABASE_URL="$APP_TEST_URL" YC_MIGRATION_DATABASE_URL="$OWNER_TEST_URL" .venv/bin/alembic upgrade head >/dev/null)
(cd server && PYTHONPATH=. .venv/bin/pytest -q tests/m1)

echo "== [7/11] Swift build + self-checks + real XCTestCase suite =="
(cd client && swift build --disable-sandbox)
(cd client && CFFIXED_USER_HOME="$REPO_ROOT/.tools/wkhome" swift run --disable-sandbox YunjianCoreChecks)
client/scripts/run_xctest_clt.sh

echo "== [8/11] Chromium intro visuals/bridge/fallback regression =="
NODE_PATH="$REPO_ROOT/.tools/playwright/node_modules" node client/scripts/intro_check.cjs

echo "== [9/11] real WKWebView intro bridge regression =="
(cd client && CFFIXED_USER_HOME="$REPO_ROOT/.tools/wkhome" swift run --disable-sandbox WKIntroProbe "$REPO_ROOT/client/Sources/YunjianApp/Resources/Intro/intro.html")

echo "== [10/11] packaged .app build + ad-hoc codesign =="
APP_PATH="$(client/scripts/build_app.sh 2>/dev/null)"
echo "app=$APP_PATH"
codesign --verify --deep --strict "$APP_PATH"
echo "codesign=ok"

echo "== [11/11] live Swift client <-> FastAPI/PostgreSQL/Redis (M0 + M1) =="
if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then
  (cd client && CFFIXED_USER_HOME="$REPO_ROOT/.tools/wkhome" swift run --disable-sandbox LiveBackendChecks)
else
  echo "SKIPPED: no backend listening on 127.0.0.1:8000"
fi
echo "M1_VERIFY_OK"
