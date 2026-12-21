#!/bin/bash
# Reproducible M0 regression: legacy compatibility, PostgreSQL migrations/RLS/budget, Swift build/self-checks, intro probes.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$REPO_ROOT"
APP_TEST_URL="postgresql+psycopg://cloudcut_app:cloudcut_local_dev@127.0.0.1:55432/cloudcut_test"
OWNER_TEST_URL="postgresql+psycopg://cloudcut_owner@127.0.0.1:55432/cloudcut_test"
mkdir -p .tools/wkhome/Library/Caches .tools/wkhome/Library/WebKit

echo "== [1/10] services =="
server/scripts/dev_infra.sh start
server/scripts/dev_infra.sh status

echo "== [2/10] legacy SQLite pytest (existing 3 tests) =="
rm -f server/test-m0-verify.db
(cd server && YC_DATABASE_URL="sqlite:///./test-m0-verify.db" YC_MAX_RETRIES=1 PYTHONPATH=. .venv/bin/pytest -q tests/test_app.py)
rm -f server/test-m0-verify.db

echo "== [3/10] fresh SQLite Alembic upgrade =="
rm -f .tools/data/m0-verify.sqlite3
(cd server && YC_DATABASE_URL="sqlite:///$REPO_ROOT/.tools/data/m0-verify.sqlite3" YC_MIGRATION_DATABASE_URL="sqlite:///$REPO_ROOT/.tools/data/m0-verify.sqlite3" .venv/bin/alembic upgrade head)

echo "== [4/10] fresh PostgreSQL test DB + Alembic upgrade =="
server/scripts/dev_infra.sh reset-test-db >/dev/null
(cd server && YC_DATABASE_URL="$APP_TEST_URL" YC_MIGRATION_DATABASE_URL="$OWNER_TEST_URL" .venv/bin/alembic upgrade head)

echo "== [5/10] M0 backend pytest (domain/auth/RLS/budget/outbox) =="
(cd server && PYTHONPATH=. .venv/bin/pytest -q tests/m0)

echo "== [6/10] Swift build + self-checks + real XCTestCase suite =="
(cd client && swift build --disable-sandbox)
(cd client && CFFIXED_USER_HOME="$REPO_ROOT/.tools/wkhome" swift run --disable-sandbox YunjianCoreChecks)
client/scripts/run_xctest_clt.sh

echo "== [7/10] Chromium intro visuals/bridge/fallback =="
NODE_PATH="$REPO_ROOT/.tools/playwright/node_modules" node client/scripts/intro_check.cjs

echo "== [8/10] real WKWebView intro bridge =="
(cd client && CFFIXED_USER_HOME="$REPO_ROOT/.tools/wkhome" swift run --disable-sandbox WKIntroProbe "$REPO_ROOT/client/Sources/YunjianApp/Resources/Intro/intro.html")

echo "== [9/10] packaged .app build + ad-hoc codesign =="
APP_PATH="$(client/scripts/build_app.sh 2>/dev/null)"
echo "app=$APP_PATH"
codesign --verify --deep --strict "$APP_PATH"
echo "codesign=ok"

echo "== [10/10] live Swift client <-> running FastAPI/PostgreSQL/Redis (if backend is up) =="
if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then
  (cd client && CFFIXED_USER_HOME="$REPO_ROOT/.tools/wkhome" swift run --disable-sandbox LiveBackendChecks)
else
  echo "SKIPPED: no backend listening on 127.0.0.1:8000"
fi
echo "M0_VERIFY_OK"
