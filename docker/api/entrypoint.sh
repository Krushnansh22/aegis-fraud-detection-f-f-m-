#!/bin/sh
# AEGIS gateway entrypoint.
# For the API process (uvicorn) this applies database migrations and optionally
# bootstraps the first administrator from AEGIS_ADMIN_* env vars, so a single
# `docker compose up -d` is a complete deploy. Worker/beat and one-off commands
# skip this block.
set -eu

if [ "${AEGIS_AUTO_MIGRATE:-true}" = "true" ] && [ "${1:-}" = "uvicorn" ]; then
  echo "[entrypoint] applying database migrations"
  python scripts/migrate_database.py --target head
  echo "[entrypoint] checking initial administrator"
  python scripts/bootstrap_admin.py
fi

exec "$@"
