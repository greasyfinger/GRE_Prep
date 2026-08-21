#!/usr/bin/env bash
# Real-model judge smoke check (M4-002).
#
# Starts a local OpenAI-compatible MLX server for the pinned prototype model,
# then grades a correct vs. a wrong understanding of a seeded word through the
# real judge and asserts the judge ranks them sanely.
#
# It NEVER fabricates results. If MLX / the model is unavailable, it records the
# exact blocker to artifacts/M4-002/BLOCKER.txt and exits non-zero, so the judge
# is still validated via pytest while the real-model check is deferred with a
# documented reason.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/backend"

ART="$ROOT/artifacts/M4-002"
mkdir -p "$ART"
BLOCKER="$ART/BLOCKER.txt"
PY="$ROOT/backend/.venv/bin/python"

MODEL="${GRE_JUDGE_MODEL:-mlx-community/Qwen2.5-7B-Instruct-4bit}"
PORT="${MLX_PORT:-8080}"
BASE_URL="http://127.0.0.1:${PORT}/v1"

record_blocker() {
  {
    echo "Judge smoke blocked at $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "Reason: $1"
    echo
    echo "Environment: $(uname -mrs); python: $("$PY" --version 2>&1 || echo missing)"
    echo
    echo "To run on Apple silicon:"
    echo "  pip install mlx-lm && python -m mlx_lm.server --model ${MODEL} --port ${PORT}"
    echo "  then: GRE_DATABASE_URL=sqlite:///\$(mktemp -d)/j.db ./scripts/judge-smoke.sh"
  } >"$BLOCKER"
  echo "JUDGE SMOKE BLOCKED: $1 (see $BLOCKER)" >&2
}

# If a server is already serving, just use it; otherwise try to start one.
server_pid=""
if ! curl -s --max-time 2 "${BASE_URL}/models" >/dev/null 2>&1; then
  if ! "$PY" -c "import mlx_lm" >/dev/null 2>&1; then
    record_blocker "mlx-lm is not installed and no server is already running on ${BASE_URL}"
    exit 3
  fi
  echo "Starting mlx_lm server for ${MODEL} on :${PORT}..." >&2
  "$PY" -m mlx_lm server --model "$MODEL" --port "$PORT" >"$ART/server.log" 2>&1 &
  server_pid=$!
  ready=0
  for _ in $(seq 1 150); do
    if curl -s --max-time 2 "${BASE_URL}/models" >/dev/null 2>&1; then ready=1; break; fi
    if ! kill -0 "$server_pid" 2>/dev/null; then break; fi
    sleep 2
  done
  if [ "$ready" -ne 1 ]; then
    kill "$server_pid" 2>/dev/null || true
    record_blocker "model server did not become ready (see $ART/server.log; weight download or memory issue)."
    exit 3
  fi
fi

# Fresh temp DB so the smoke never touches a real learner database.
TMPDB="$(mktemp -d)/judge_smoke.db"
GRE_DATABASE_URL="sqlite:///${TMPDB}" \
  "$PY" -m app.tutor.eval.judge_smoke --base-url "$BASE_URL" --model "$MODEL" \
  | tee "$ART/result.txt"
rc="${PIPESTATUS[0]}"

[ -n "$server_pid" ] && { kill "$server_pid" 2>/dev/null || true; wait "$server_pid" 2>/dev/null || true; }
exit "$rc"
