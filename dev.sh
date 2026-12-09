#!/usr/bin/env bash
# Start the Preppy backend (port 8765) and frontend (port 5173).
set -euo pipefail
cd "$(dirname "$0")"

[ -f .env ] && set -a && . ./.env && set +a

.venv/bin/uvicorn backend.main:app --port 8765 --reload --reload-dir backend &
BACK=$!
trap 'kill $BACK 2>/dev/null' EXIT

cd frontend && npm run dev
