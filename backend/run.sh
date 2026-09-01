#!/usr/bin/env bash
# Start the API + MCP server. Pass --public to also open an ngrok tunnel.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
    python3 -m venv .venv
    ./.venv/bin/pip install -q -r requirements.txt
fi

[ -f .env ] || { echo "backend/.env is missing — copy .env.example and fill in DATABASE_URL"; exit 1; }

exec ./.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
