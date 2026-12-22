#!/usr/bin/env sh
set -eu

export DB_PATH="${DB_PATH:-/data/huishoudboekje.db}"
export OPTIONS_PATH="${OPTIONS_PATH:-/data/options.json}"
export PORT="${PORT:-8099}"

if [ -x /opt/venv/bin/python ]; then
  exec /opt/venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT}"
fi

exec python3 -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT}"
