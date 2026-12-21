#!/bin/bash
# M2 PARTIAL backend gate only. This is not final M2 acceptance: real local ASR/LLM/generative models are blocked.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$REPO_ROOT"
APP='postgresql+psycopg://cloudcut_app:cloudcut_local_dev@127.0.0.1:55432/cloudcut_test'
OWNER='postgresql+psycopg://cloudcut_owner@127.0.0.1:55432/cloudcut_test'
server/scripts/dev_infra.sh start
server/scripts/build_vision_helper.sh
server/scripts/build_tts_helper.sh
for suite in m0 m1 m1_1 m2; do
  echo "== fresh PostgreSQL 0005 -> tests/$suite =="
  server/scripts/dev_infra.sh reset-test-db >/dev/null
  (cd server && YC_DATABASE_URL="$APP" YC_MIGRATION_DATABASE_URL="$OWNER" .venv/bin/alembic upgrade head >/dev/null 2>&1)
  (cd server && PYTHONPATH=. .venv/bin/pytest -q "tests/$suite")
done
echo "== Swift build + XCTest =="
(cd client && swift build --disable-sandbox)
client/scripts/run_xctest_clt.sh
echo "M2_ORCHESTRATION_REGRESSION_ONLY (OSS model adapters blocked; skipped legacy substitutes are NOT passes; not final M2 acceptance)"
