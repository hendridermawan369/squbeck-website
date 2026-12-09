#!/usr/bin/env bash
# macOS/Linux equivalent of START_SERVER.bat
set -euo pipefail
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
pip install -q -r requirements.txt
[ -f .env ] || cp .env.example .env
set -a; . ./.env; set +a
mkdir -p storage
python -m alembic upgrade head
exec python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
