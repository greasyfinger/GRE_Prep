#!/usr/bin/env bash
# Smoke test the local Docker composition:
#   1. Build and start services; wait for health.
#   2. Verify the backend API answers directly and through the frontend proxy.
#   3. Prove SQLite state on the named volume survives service recreation.
#   4. Tear down (containers), preserving the volume, then clean up fully.
#
# Evidence is written to artifacts/P1-004/commands.txt.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

ART="artifacts/P1-004"
mkdir -p "$ART"
LOG="$ART/commands.txt"
: > "$LOG"

log() { echo "$@" | tee -a "$LOG"; }
run() { log "\$ $*"; "$@" 2>&1 | tee -a "$LOG"; }

BACKEND_URL="http://127.0.0.1:8000/api/v1"
FRONTEND_URL="http://127.0.0.1:8080"

cleanup() {
  log "== cleanup: docker compose down -v =="
  docker compose down -v >>"$LOG" 2>&1 || true
}
trap cleanup EXIT

log "== docker compose config (validation) =="
docker compose config >/dev/null
log "config OK"

log "== build & start =="
run docker compose up -d --build

wait_healthy() {
  local svc="$1" tries=60
  for _ in $(seq 1 "$tries"); do
    local state
    state="$(docker compose ps --format '{{.Service}} {{.Health}}' | awk -v s="$svc" '$1==s{print $2}')"
    if [ "$state" = "healthy" ]; then return 0; fi
    sleep 2
  done
  log "service $svc did not become healthy"
  docker compose ps | tee -a "$LOG"
  docker compose logs "$svc" | tail -50 | tee -a "$LOG"
  return 1
}

log "== wait for backend health =="
wait_healthy backend
log "== wait for frontend health =="
wait_healthy frontend

log "== backend health (direct) =="
run curl -fsS "$BACKEND_URL/health"
echo | tee -a "$LOG"

log "== backend version through frontend proxy =="
run curl -fsS "$FRONTEND_URL/api/v1/version"
echo | tee -a "$LOG"

log "== persistence: write a marker row into the SQLite file on the volume =="
MARKER="smoke-$(date +%s)"
docker compose exec -T backend python - "$MARKER" <<'PY' | tee -a "$LOG"
import sqlite3, sys
marker = sys.argv[1]
con = sqlite3.connect("/data/gre_prep.db")
con.execute("CREATE TABLE IF NOT EXISTS smoke_marker (value TEXT)")
con.execute("INSERT INTO smoke_marker (value) VALUES (?)", (marker,))
con.commit()
print("wrote", marker)
con.close()
PY

log "== recreate backend service (force new container) =="
run docker compose up -d --force-recreate --no-deps backend
wait_healthy backend

log "== persistence: read the marker back after recreation =="
READBACK="$(docker compose exec -T backend python - <<'PY'
import sqlite3
con = sqlite3.connect("/data/gre_prep.db")
row = con.execute("SELECT value FROM smoke_marker ORDER BY rowid DESC LIMIT 1").fetchone()
print(row[0] if row else "MISSING")
con.close()
PY
)"
log "readback: $READBACK"

if [ "$READBACK" != "$MARKER" ]; then
  log "FAIL: SQLite state did not survive recreation (expected $MARKER, got $READBACK)"
  exit 1
fi

log "PASS: SQLite state survived service recreation ($READBACK)"
log "== smoke-compose.sh: all checks passed =="
