#!/bin/sh
# Container entrypoint: run DB migrations, then start the API.
# The free Render tier has no pre-deploy hook, so migrations run here.
# A failed migration aborts startup so the API never serves an incomplete schema.
set -e

echo "Running database migrations (alembic upgrade head)..."
alembic upgrade head

echo "Starting uvicorn..."
# Background jobs and the streaming registry are process-local: use one worker.
exec uvicorn acciones_ud.main:app --host 0.0.0.0 --port 8000 --workers 1
