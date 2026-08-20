#!/usr/bin/env bash
# Security & privacy gate (P6-003).
#
# Fails (non-zero) on any hard security violation:
#   1. Committed secrets, local databases, datasets, or model weights.
#   2. Non-localhost default binding, permissive CORS, or missing input limits
#      (asserted by the security pytest module, which also proves the tutor
#      cannot escape its source/tool allowlists).
#   3. The tutor tool allowlist is exactly the two semantic lookups.
#
# Dependency audits (pip-audit / npm audit) are run when available and reported;
# advisories are surfaced but do not fail the gate by default (local-first app,
# no remote exposure) — pass STRICT_AUDIT=1 to make them fail the gate.
#
# Evidence is written to artifacts/P6-003/security.txt.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

ART="artifacts/P6-003"
mkdir -p "$ART"
LOG="$ART/security.txt"
: > "$LOG"

log() { echo "$@" | tee -a "$LOG"; }
run() { log "\$ $*"; "$@" 2>&1 | tee -a "$LOG"; }

FAIL=0
fail() { log "FAIL: $*"; FAIL=1; }

PYTHON="backend/.venv/bin/python"
[ -x "$PYTHON" ] || PYTHON="python3"

log "== 1. Tracked-file scan for secrets / data / models =="
# Only inspect git-tracked files, so local (ignored) DBs/artifacts don't trip it.
TRACKED="$(git ls-files)"

# 1a. Forbidden binary/data/model artifacts by extension or path.
BAD_PATHS="$(printf '%s\n' "$TRACKED" | grep -E \
  '(\.db|\.db-wal|\.db-shm|\.sqlite3?|\.safetensors|\.gguf|\.env|\.pt|\.onnx)$' || true)"
# The deterministic test fixture JSONs under fixtures/ are allowed; raw datasets
# under data/ are not.
DATA_DIRS="$(printf '%s\n' "$TRACKED" | grep -E '^data/(raw|downloads)/' || true)"
if [ -n "$BAD_PATHS" ]; then
  fail "forbidden artifacts are tracked in git:"
  printf '%s\n' "$BAD_PATHS" | tee -a "$LOG"
else
  log "  no tracked db/model/env/dataset artifacts"
fi
if [ -n "$DATA_DIRS" ]; then
  fail "raw dataset directories are tracked in git:"
  printf '%s\n' "$DATA_DIRS" | tee -a "$LOG"
fi

log "== 1b. Heuristic secret-content scan of tracked text files =="
# Look for obvious secret assignments. Excludes docs/tests/examples and this
# script. A hit is a hard failure.
SECRET_HITS="$(git grep -nIE \
  '(AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|xox[baprs]-[0-9A-Za-z-]{10,}|ghp_[0-9A-Za-z]{30,})' \
  -- ':!*.md' ':!scripts/security-check.sh' ':!tests/**' ':!backend/tests/**' 2>/dev/null || true)"
if [ -n "$SECRET_HITS" ]; then
  fail "possible committed secrets:"
  printf '%s\n' "$SECRET_HITS" | tee -a "$LOG"
else
  log "  no obvious secret material in tracked files"
fi

log "== 2. Security & privacy invariants (pytest) =="
if ! ( cd backend && "$ROOT/$PYTHON" -m pytest tests/security -q ) 2>&1 | tee -a "$LOG"; then
  fail "security pytest module failed"
fi

log "== 3. Tutor tool allowlist is exactly the two semantic lookups =="
ALLOW="$(cd backend && "$ROOT/$PYTHON" - <<'PY'
from app.tutor.tools import ALLOWLISTED_TOOL_NAMES
print(",".join(sorted(ALLOWLISTED_TOOL_NAMES)))
PY
)"
log "  allowlist: $ALLOW"
if [ "$ALLOW" != "lookup_etymology,lookup_lexical_relations" ]; then
  fail "unexpected tutor tool allowlist: $ALLOW"
fi

log "== 4. Default binding is localhost =="
HOST="$(cd backend && "$ROOT/$PYTHON" - <<'PY'
from app.config import Settings
print(Settings().host)
PY
)"
log "  default host: $HOST"
case "$HOST" in
  127.0.0.1|localhost|::1) : ;;
  *) fail "default host is not localhost: $HOST" ;;
esac

log "== 5. Dependency audits (best-effort) =="
STRICT_AUDIT="${STRICT_AUDIT:-0}"
if "$ROOT/$PYTHON" -c "import importlib.util,sys; sys.exit(0 if importlib.util.find_spec('pip_audit') else 1)"; then
  if ! ( cd backend && "$ROOT/$PYTHON" -m pip_audit ) 2>&1 | tee -a "$LOG"; then
    log "  pip-audit reported advisories"
    [ "$STRICT_AUDIT" = "1" ] && fail "pip-audit advisories (STRICT_AUDIT=1)"
  fi
else
  log "  pip-audit not installed; skipping Python dependency audit"
fi
if command -v npm >/dev/null 2>&1 && [ -f frontend/package-lock.json ]; then
  if ! ( cd frontend && npm audit --omit=dev ) >>"$LOG" 2>&1; then
    log "  npm audit reported advisories (see log)"
    [ "$STRICT_AUDIT" = "1" ] && fail "npm audit advisories (STRICT_AUDIT=1)"
  fi
else
  log "  npm/package-lock not available; skipping JS dependency audit"
fi

log ""
if [ "$FAIL" -ne 0 ]; then
  log "== security-check.sh: FAILED =="
  exit 1
fi
log "== security-check.sh: all hard checks passed =="
