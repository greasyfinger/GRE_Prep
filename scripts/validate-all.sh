#!/usr/bin/env bash
# Full release-candidate validation (P6-004).
#
# Runs every documented quality gate in sequence and reports a per-gate
# pass/fail summary. Intended to be runnable from a clean checkout (after the
# documented setup: backend venv installed, frontend `npm ci`, e2e deps +
# chromium installed). Each gate's raw output is teed under
# artifacts/P6-004/, and Playwright screenshots/reports are archived there.
#
# Exit code is non-zero if any gate fails. Set SKIP_E2E=1 to skip the browser
# gates (useful on machines without a browser); the summary marks them skipped.
set -uo pipefail  # NOTE: not -e; we want to run every gate and summarize.

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

ART="artifacts/P6-004"
mkdir -p "$ART/playwright"
SUMMARY="$ART/summary.txt"
: > "$SUMMARY"

PYTHON="backend/.venv/bin/python"
RUFF="backend/.venv/bin/ruff"
MYPY="backend/.venv/bin/mypy"
PYTEST="backend/.venv/bin/pytest"

declare -a NAMES=()
declare -a RESULTS=()
OVERALL=0

# gate <name> <logfile> <command...>
gate() {
  local name="$1"; shift
  local logfile="$1"; shift
  echo ""
  echo "==================== GATE: $name ===================="
  if "$@" >"$ART/$logfile" 2>&1; then
    echo "PASS: $name"
    NAMES+=("$name"); RESULTS+=("PASS")
  else
    echo "FAIL: $name (see $ART/$logfile)"
    tail -20 "$ART/$logfile" || true
    NAMES+=("$name"); RESULTS+=("FAIL")
    OVERALL=1
  fi
}

skip() {
  local name="$1" reason="$2"
  echo ""
  echo "SKIP: $name ($reason)"
  NAMES+=("$name"); RESULTS+=("SKIP")
}

# --- Backend gates -----------------------------------------------------------
gate "backend: ruff check"        "backend-ruff.txt"        bash -c "cd backend && '$ROOT/$RUFF' check ."
gate "backend: ruff format check" "backend-ruff-format.txt" bash -c "cd backend && '$ROOT/$RUFF' format --check ."
gate "backend: mypy"              "backend-mypy.txt"        bash -c "cd backend && '$ROOT/$MYPY' app"
gate "backend: pytest"            "backend-pytest.txt"      bash -c "cd backend && '$ROOT/$PYTEST' -q"

# --- Frontend gates ----------------------------------------------------------
gate "frontend: lint"  "frontend-lint.txt"  bash -c "cd frontend && npm run lint"
gate "frontend: test"  "frontend-test.txt"  bash -c "cd frontend && npm run test -- --run"
gate "frontend: build" "frontend-build.txt" bash -c "cd frontend && npm run build"

# --- Contract gate -----------------------------------------------------------
gate "contract: openapi drift" "openapi.txt" ./scripts/check-openapi.sh

# --- Security & offline gates ------------------------------------------------
gate "security: security-check" "security-check.txt" ./scripts/security-check.sh
gate "offline: offline-smoke"   "offline-smoke.txt"  ./scripts/offline-smoke.sh

# --- Browser gates -----------------------------------------------------------
if [ "${SKIP_E2E:-0}" = "1" ]; then
  skip "e2e: critical journeys" "SKIP_E2E=1"
  skip "e2e: accessibility"     "SKIP_E2E=1"
  skip "e2e: responsive"        "SKIP_E2E=1"
else
  # e2e webServers need the built frontend; the frontend:build gate above made it.
  gate "e2e: critical journeys" "e2e-journeys.txt" bash -c "npm --prefix tests/e2e run test"
  gate "e2e: accessibility"     "e2e-a11y.txt"     bash -c "npm --prefix tests/e2e run test:a11y"
  gate "e2e: responsive"        "e2e-responsive.txt" bash -c "npm --prefix tests/e2e run test:responsive"
  # Archive screenshots + the HTML report.
  cp tests/e2e/screenshots/*.png "$ART/playwright/" 2>/dev/null || true
  [ -d tests/e2e/playwright-report ] && cp -R tests/e2e/playwright-report "$ART/playwright/report" 2>/dev/null || true
fi

# --- Summary -----------------------------------------------------------------
{
  echo "Release-candidate validation summary"
  echo "generated: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo ""
  for i in "${!NAMES[@]}"; do
    printf '  %-28s %s\n' "${NAMES[$i]}" "${RESULTS[$i]}"
  done
  echo ""
  if [ "$OVERALL" -eq 0 ]; then
    echo "OVERALL: PASS"
  else
    echo "OVERALL: FAIL"
  fi
} | tee "$SUMMARY"

exit "$OVERALL"
