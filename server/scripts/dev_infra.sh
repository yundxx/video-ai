#!/bin/bash
# User-local PostgreSQL + Redis lifecycle for CloudCut M0. No sudo, no system settings.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TOOLS="$REPO_ROOT/.tools"
RUNTIME="$TOOLS/runtime/bin"
REDIS="$TOOLS/bin/redis-server"
REDIS_CLI="$TOOLS/bin/redis-cli"
PGDATA="$TOOLS/data/postgres"
PGSOCK="$TOOLS/data/pg-sock"
PGLOG="$TOOLS/data/postgres.log"
PGPORT=55432
REDISPORT=56379
mkdir -p "$PGSOCK" "$TOOLS/data/redis" "$TOOLS/home"

pg_ready() { "$RUNTIME/pg_isready" -h 127.0.0.1 -p "$PGPORT" >/dev/null 2>&1; }
redis_ready() { "$REDIS_CLI" -h 127.0.0.1 -p "$REDISPORT" ping >/dev/null 2>&1; }

start_postgres() {
  if pg_ready; then return 0; fi
  if [ ! -f "$PGDATA/PG_VERSION" ]; then
    HOME="$TOOLS/home" "$RUNTIME/initdb" -D "$PGDATA" -U cloudcut_owner --auth=trust \
      --encoding=UTF8 --no-locale >/dev/null
  fi
  HOME="$TOOLS/home" "$RUNTIME/pg_ctl" -D "$PGDATA" -l "$PGLOG" \
    -o "-p $PGPORT -h 127.0.0.1 -k $PGSOCK" start >/dev/null
  for _ in 1 2 3 4 5 6 7 8 9 10; do pg_ready && return 0; sleep 0.5; done
  echo "PostgreSQL failed to start; see $PGLOG" >&2
  return 1
}

start_redis() {
  if redis_ready; then return 0; fi
  "$REDIS" --port "$REDISPORT" --bind 127.0.0.1 --protected-mode yes --daemonize yes \
    --dir "$TOOLS/data/redis" --pidfile "$TOOLS/data/redis/redis.pid" \
    --logfile "$TOOLS/data/redis/redis.log" --save "" --appendonly no >/dev/null
  for _ in 1 2 3 4 5 6 7 8 9 10; do redis_ready && return 0; sleep 0.2; done
  echo "Redis failed to start; see $TOOLS/data/redis/redis.log" >&2
  return 1
}

ensure_database() {
  local name="$1"
  local psql=("$RUNTIME/psql" -h 127.0.0.1 -p "$PGPORT" -U cloudcut_owner -d postgres -v ON_ERROR_STOP=1)
  if [ "$("${psql[@]}" -tAc "SELECT 1 FROM pg_roles WHERE rolname='cloudcut_app'")" != "1" ]; then
    "${psql[@]}" -c "CREATE ROLE cloudcut_app LOGIN PASSWORD 'cloudcut_local_dev' NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE" >/dev/null
  fi
  if [ "$("${psql[@]}" -tAc "SELECT 1 FROM pg_database WHERE datname='$name'")" != "1" ]; then
    "$RUNTIME/createdb" -h 127.0.0.1 -p "$PGPORT" -U cloudcut_owner -O cloudcut_owner "$name"
  fi
}

init_env() {
  local env_file="$REPO_ROOT/server/.env"
  if [ -f "$env_file" ]; then return 0; fi
  ROOT_FOR_ENV="$REPO_ROOT" python3 - <<'PY' > "$env_file"
import os, secrets
root = os.environ["ROOT_FOR_ENV"]
print("YC_ENVIRONMENT=local")
print("YC_DATABASE_URL=postgresql+psycopg://cloudcut_app:cloudcut_local_dev@127.0.0.1:55432/cloudcut")
print("YC_MIGRATION_DATABASE_URL=postgresql+psycopg://cloudcut_owner@127.0.0.1:55432/cloudcut")
print(f"YC_REDIS_URL=redis://127.0.0.1:56379/0")
print(f"YC_JWT_SECRET={secrets.token_urlsafe(48)}")
print("YC_BOOTSTRAP_ADMIN_EMAIL=admin@cloudcut-ai.com")
print(f"YC_BOOTSTRAP_ADMIN_PASSWORD={secrets.token_urlsafe(24)}")
print("YC_BOOTSTRAP_ADMIN_NAME=云剪管理员")
print("YC_BOOTSTRAP_TENANT_NAME=云剪默认工作区")
print("YC_BOOTSTRAP_TENANT_SLUG=default")
print(f"YC_FFMPEG_PATH={root}/.tools/runtime/bin/ffmpeg")
print(f"YC_FFPROBE_PATH={root}/.tools/runtime/bin/ffprobe")
chrome = f"{root}/.tools/chrome/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
print(f'YC_CHROMIUM_PATH="{chrome}"')
PY
  chmod 600 "$env_file"
}

case "${1:-status}" in
  bootstrap)
    start_postgres
    ensure_database cloudcut
    start_redis
    init_env
    echo "PostgreSQL: 127.0.0.1:$PGPORT (cloudcut, cloudcut_test)"
    echo "Redis: 127.0.0.1:$REDISPORT"
    echo "Local env: server/.env"
    ;;
  start)
    start_postgres
    start_redis
    ;;
  stop)
    if pg_ready; then HOME="$TOOLS/home" "$RUNTIME/pg_ctl" -D "$PGDATA" stop -m fast >/dev/null; fi
    if redis_ready; then "$REDIS_CLI" -h 127.0.0.1 -p "$REDISPORT" shutdown nosave >/dev/null || true; fi
    ;;
  status)
    pg_ready && echo "postgres=ok port=$PGPORT" || echo "postgres=down port=$PGPORT"
    redis_ready && echo "redis=ok port=$REDISPORT" || echo "redis=down port=$REDISPORT"
    ;;
  reset-test-db)
    start_postgres
    "$RUNTIME/dropdb" -h 127.0.0.1 -p "$PGPORT" -U cloudcut_owner --if-exists --force cloudcut_test
    ensure_database cloudcut_test
    echo "cloudcut_test recreated"
    ;;
  reset-dev-db)
    start_postgres
    "$RUNTIME/dropdb" -h 127.0.0.1 -p "$PGPORT" -U cloudcut_owner --if-exists --force cloudcut
    ensure_database cloudcut
    echo "cloudcut recreated (run alembic upgrade head and bootstrap_admin)"
    ;;
  init-env)
    init_env
    echo "server/.env ready"
    ;;
  *)
    echo "Usage: $0 {bootstrap|start|stop|status|reset-test-db|reset-dev-db|init-env}" >&2
    exit 2
    ;;
esac
