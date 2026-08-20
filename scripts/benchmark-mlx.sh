#!/usr/bin/env bash
# Benchmark candidate MLX tutor models (P4-006).
#
# For each candidate 7B-10B instruct model at 4-bit, this script:
#   1. Starts a local OpenAI-compatible MLX server (mlx_lm.server).
#   2. Runs the committed evaluation set through the tutor harness.
#   3. Writes a JSON report under artifacts/P4-006/benchmarks/.
#
# It NEVER fabricates results. If MLX / a real model is unavailable (e.g. no
# Apple-silicon runtime, no mlx-lm, or the weights cannot be downloaded), the
# script records the exact external blocker to
# artifacts/P4-006/benchmarks/BLOCKER.txt and exits non-zero, so the harness is
# still validated (via pytest) while the real benchmark is deferred with a
# documented reason.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/backend"

ART="$ROOT/artifacts/P4-006/benchmarks"
mkdir -p "$ART"
BLOCKER="$ART/BLOCKER.txt"
PY="$ROOT/backend/.venv/bin/python"

# Candidate models to evaluate at 4-bit (compare 8-bit only if quality needs it).
CANDIDATES=(
  "mlx-community/Qwen2.5-7B-Instruct-4bit"
  "mlx-community/Qwen2.5-14B-Instruct-4bit"
  "mlx-community/Ministral-8B-Instruct-2410-4bit"
)
PORT="${MLX_PORT:-8080}"
BASE_URL="http://127.0.0.1:${PORT}/v1"

record_blocker() {
  {
    echo "MLX benchmark blocked at $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "Reason: $1"
    echo
    echo "Environment:"
    echo "  uname: $(uname -mrs)"
    echo "  python: $("$PY" --version 2>&1 || echo 'venv python missing')"
    echo
    echo "To run the real benchmark on Apple silicon:"
    echo "  1. pip install mlx-lm"
    echo "  2. python -m mlx_lm.server --model ${CANDIDATES[0]} --port ${PORT}"
    echo "  3. re-run scripts/benchmark-mlx.sh"
    echo
    echo "The evaluation harness itself is validated without a model via:"
    echo "  cd backend && pytest tests/tutor/test_eval_harness.py -q"
  } > "$BLOCKER"
  echo "Recorded blocker to $BLOCKER" >&2
}

# --- Preconditions: Apple silicon + mlx-lm ---------------------------------

if [ "$(uname -s)" != "Darwin" ] || [ "$(uname -m)" != "arm64" ]; then
  record_blocker "MLX requires Apple silicon (arm64 macOS); found $(uname -sm)."
  exit 3
fi

if ! "$PY" -c "import mlx_lm" >/dev/null 2>&1; then
  # Try a bounded install (uv, since the venv is uv-managed and has no pip).
  # If offline or it fails, record the blocker.
  if command -v uv >/dev/null 2>&1; then
    uv pip install --python "$PY" "mlx-lm>=0.19" >/dev/null 2>&1 || true
  fi
  if ! "$PY" -c "import mlx_lm" >/dev/null 2>&1; then
    record_blocker "mlx-lm is not installed and could not be installed (offline or unavailable)."
    exit 3
  fi
fi

# --- Run each candidate -----------------------------------------------------

overall_rc=1
for model in "${CANDIDATES[@]}"; do
  safe="$(echo "$model" | tr '/:' '__')"
  echo "== Benchmarking $model ==" >&2

  # Start the server in the background; give it time to load weights.
  "$PY" -m mlx_lm server --model "$model" --port "$PORT" >"$ART/${safe}.server.log" 2>&1 &
  server_pid=$!
  # Wait up to 5 minutes for weights to download/load and the port to open.
  ready=0
  for _ in $(seq 1 150); do
    if curl -s --max-time 2 "http://127.0.0.1:${PORT}/v1/models" >/dev/null 2>&1; then
      ready=1
      break
    fi
    if ! kill -0 "$server_pid" 2>/dev/null; then
      break  # server died (e.g. download failed)
    fi
    sleep 2
  done

  if [ "$ready" -ne 1 ]; then
    kill "$server_pid" 2>/dev/null || true
    record_blocker "model server for $model did not become ready (see ${safe}.server.log; likely weight download failed or insufficient memory)."
    continue
  fi

  # Resolve the exact revision if the server exposes it; else 'served'.
  rev="served"
  "$PY" -m app.tutor.eval.benchmark_cli \
    --base-url "$BASE_URL" \
    --model "$model" \
    --revision "$rev" \
    --quantization 4bit \
    --out "$ART/${safe}.json"
  rc=$?
  kill "$server_pid" 2>/dev/null || true
  wait "$server_pid" 2>/dev/null || true

  if [ "$rc" -eq 0 ]; then
    echo "PASS: $model met thresholds; report at $ART/${safe}.json" >&2
    overall_rc=0
    break  # first model meeting thresholds is pinned
  else
    echo "$model did not meet thresholds (rc=$rc); see $ART/${safe}.json" >&2
  fi
done

exit "$overall_rc"
