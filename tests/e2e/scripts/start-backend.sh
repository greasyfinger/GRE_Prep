#!/usr/bin/env bash
# Start the backend for E2E with a fresh, deterministically-seeded SQLite DB
# and the test-clock endpoint enabled. Never used in production.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
cd "$ROOT/backend"

DB_DIR="${GRE_E2E_DB_DIR:-$ROOT/tests/e2e/.tmp}"
mkdir -p "$DB_DIR"
DB_FILE="$DB_DIR/e2e.db"
rm -f "$DB_FILE" "$DB_FILE-shm" "$DB_FILE-wal"

export GRE_ENV=test
export GRE_DATABASE_URL="sqlite:///$DB_FILE"
export GRE_ENABLE_TEST_CLOCK=1
export GRE_ENABLE_TEST_JUDGE=1
export GRE_DAILY_NEW_LIMIT=10
export GRE_CORS_ORIGINS="http://127.0.0.1:4173,http://localhost:4173"

PY="$ROOT/backend/.venv/bin/python"

# Migrate and seed the deterministic fixture, then enrich it (etymology,
# pronunciation, and lexical relations from the pinned local snapshots) so
# attribution is exercised end-to-end.
"$ROOT/backend/.venv/bin/alembic" upgrade head
"$PY" -m app.cli import-fixture "$ROOT/fixtures/vocabulary.json"
"$PY" -m app.cli enrich \
  --wiktionary "$ROOT/fixtures/wiktionary.jsonl" \
  --oewn "$ROOT/fixtures/oewn.json" \
  --source-version e2e-fixture-2026.01

exec "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port 8099
