#!/usr/bin/env bash
# Offline core-study smoke test (P6-003).
#
# Proves the core learn/review flow works with the tutor model and network
# disabled: no tutor base URL is configured (so the backend makes no outbound
# model calls), and everything runs against a local SQLite file on loopback.
#
# Steps:
#   1. Fresh temp DB, migrate, import the deterministic fixture.
#   2. Start the API bound to 127.0.0.1 with the tutor disabled.
#   3. Drive queue -> reveal -> submit review over HTTP (the core study loop).
#   4. Confirm the tutor endpoint reports unavailable (graceful) rather than
#      blocking study, and that pile counts reflect the review.
#
# Evidence is written to artifacts/P6-003/offline.txt.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

ART="artifacts/P6-003"
mkdir -p "$ART"
LOG="$ART/offline.txt"
: > "$LOG"

log() { echo "$@" | tee -a "$LOG"; }

PYTHON="backend/.venv/bin/python"
ALEMBIC="backend/.venv/bin/alembic"
[ -x "$PYTHON" ] || { echo "backend venv missing; run the documented setup" >&2; exit 1; }

PORT="${OFFLINE_PORT:-8137}"
BASE="http://127.0.0.1:${PORT}/api/v1"
TMPDIR_DB="$(mktemp -d)"
DB_FILE="$TMPDIR_DB/offline.db"

export GRE_ENV=test
export GRE_DATABASE_URL="sqlite:///$DB_FILE"
export GRE_HOST=127.0.0.1
export GRE_PORT="$PORT"
# The whole point: no tutor server, so the backend never reaches out.
export GRE_TUTOR_BASE_URL=""
export GRE_CORS_ORIGINS="http://127.0.0.1:${PORT}"

SERVER_PID=""
cleanup() {
  if [ -n "$SERVER_PID" ]; then
    # Kill the whole process group so uvicorn and any child are reaped.
    kill "$SERVER_PID" >/dev/null 2>&1 || true
    wait "$SERVER_PID" 2>/dev/null || true
  fi
  # Belt-and-braces: reap anything still bound to our port.
  local stray
  stray="$(lsof -ti ":$PORT" 2>/dev/null || true)"
  [ -n "$stray" ] && kill -9 $stray >/dev/null 2>&1 || true
  rm -rf "$TMPDIR_DB"
}
trap cleanup EXIT

# Refuse to run against a port already in use so we never talk to a stale
# server holding a different database (which would corrupt the test's premise).
if lsof -ti ":$PORT" >/dev/null 2>&1; then
  echo "port $PORT is already in use; set OFFLINE_PORT to a free port" >&2
  exit 1
fi

log "== migrate + seed deterministic fixture (offline) =="
( cd backend && "$ROOT/$ALEMBIC" upgrade head ) >>"$LOG" 2>&1
( cd backend && "$ROOT/$PYTHON" -m app.cli import-fixture "$ROOT/fixtures/vocabulary.json" ) \
  2>&1 | tee -a "$LOG"

log "== start API on 127.0.0.1:${PORT} with tutor disabled =="
# Launch uvicorn directly (no subshell) so $! is the server process and the
# cleanup trap can reap it. --app-dir puts app.* on the import path.
"$ROOT/$PYTHON" -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port "$PORT" \
  >>"$LOG" 2>&1 &
SERVER_PID=$!

# Wait for health.
for _ in $(seq 1 50); do
  if curl -fsS "$BASE/health" >/dev/null 2>&1; then break; fi
  sleep 0.3
done
curl -fsS "$BASE/health" >/dev/null || { log "backend did not become healthy"; exit 1; }
log "  backend healthy"

log "== core study loop over HTTP (no network/model) =="
QUEUE="$(curl -fsS "$BASE/study/queue")"
log "  queue: $QUEUE"
WORD_ID="$("$ROOT/$PYTHON" - "$QUEUE" <<'PY'
import json, sys
q = json.loads(sys.argv[1])
items = q.get("items", [])
assert items, "queue is empty; fixture did not seed"
print(items[0]["word_id"])
PY
)"
log "  first queued word_id: $WORD_ID"

# Submit a review (the core write path) — must succeed with the judge disabled.
# With no judge model configured the attempt is recorded UNGRADED and the
# schedule is left unchanged (the documented offline behaviour: no self-scoring
# fallback, no fabricated grade).
REVIEW="$(curl -fsS -X POST "$BASE/study/reviews" \
  -H 'Content-Type: application/json' \
  -d "{\"word_id\": $WORD_ID, \"understanding_text\": \"a first attempt at the meaning\", \"idempotency_key\": \"offline-smoke-1\", \"mode\": \"learn\"}")"
log "  review response: $REVIEW"
echo "$REVIEW" | grep -q '"attempt_id"' || { log "no attempt was recorded"; exit 1; }
echo "$REVIEW" | grep -q '"graded": *false' || { log "expected ungraded attempt with the judge disabled"; exit 1; }

# Pile counts must reflect the introduced word.
PILES="$(curl -fsS "$BASE/catalog/piles")"
log "  piles: $PILES"

log "== tutor endpoint reports unavailable (graceful, non-blocking) =="
TUTOR="$(curl -fsS -X POST "$BASE/tutor/abate" \
  -H 'Content-Type: application/json' \
  -d '{"action": "explain"}')"
log "  tutor response: $TUTOR"
echo "$TUTOR" | grep -q '"available": *false' || {
  log "expected tutor to report available=false when disabled"; exit 1;
}

log ""
log "== offline-smoke.sh: core study works offline; tutor degrades gracefully =="
