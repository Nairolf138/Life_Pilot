#!/bin/sh
set -eu

if [ "${1:-}" != "--skip-migrations" ]; then
  python -m app.db.migrate /srv/database
fi
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers
