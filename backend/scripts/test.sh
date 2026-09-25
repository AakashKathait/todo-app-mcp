#!/usr/bin/env bash
# Run the backend tests against the dedicated test database — never the dev one.
#
#   scripts/test.sh                      # everything
#   scripts/test.sh tests/test_tasks.py  # one file (any test-runner args work)
#
# Creates the test database on first use and applies any pending migrations to
# it, so it always matches supabase/migrations/. Needs `supabase start`.
set -euo pipefail
cd "$(dirname "$0")/.."

TEST_DATABASE_URL="${TEST_DATABASE_URL:-postgresql://postgres:postgres@127.0.0.1:54322/tasks_test}"

# The tests empty every table between cases. Refuse outright unless the target
# is a database whose name says it is disposable.
db_name="${TEST_DATABASE_URL##*/}"
db_name="${db_name%%\?*}"
case "$db_name" in
  *_test) ;;
  *) echo "Refusing to run: TEST_DATABASE_URL must name a *_test database (got '$db_name')." >&2; exit 1 ;;
esac

uv sync --quiet --extra dev --extra test

# Create the database if it is missing, from the cluster's maintenance database.
./.venv/bin/python - "$TEST_DATABASE_URL" <<'EOF'
import sys
import psycopg

url = sys.argv[1]
name = url.rsplit("/", 1)[1].split("?", 1)[0]
admin_url = url.rsplit("/", 1)[0] + "/postgres"
with psycopg.connect(admin_url, autocommit=True) as conn:
    exists = conn.execute("select 1 from pg_database where datname = %s", (name,)).fetchone()
    if not exists:
        conn.execute(f'create database "{name}"')
        print(f"created database {name}")
EOF

(cd .. && supabase migration up --db-url "$TEST_DATABASE_URL" >/dev/null)

export DATABASE_URL="$TEST_DATABASE_URL"
exec ./.venv/bin/python -m pytest "$@"
