#!/usr/bin/env bash
# Start the API + MCP server against whatever DATABASE_URL backend/.env names
# (by default the Supabase CLI local stack — run `supabase start` first).
set -euo pipefail
cd "$(dirname "$0")"

[ -f .env ] || { echo "backend/.env is missing — copy .env.example"; exit 1; }

if command -v uv >/dev/null; then
    uv sync --quiet --extra dev
else
    # Fallback without uv: a plain venv from requirements.txt.
    [ -d .venv ] || { python3 -m venv .venv && ./.venv/bin/pip install -q -r requirements.txt; }
fi

exec ./.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
