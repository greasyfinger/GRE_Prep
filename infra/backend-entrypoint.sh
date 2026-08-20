#!/usr/bin/env sh
# Apply migrations to head, then start the API. The SQLite file lives on the
# mounted /data volume so learner state survives container recreation.
set -eu

echo "[entrypoint] running database migrations..."
alembic upgrade head

echo "[entrypoint] starting uvicorn on ${GRE_HOST:-0.0.0.0}:${GRE_PORT:-8000}"
exec uvicorn app.main:app --host "${GRE_HOST:-0.0.0.0}" --port "${GRE_PORT:-8000}"
