#!/usr/bin/env bash
# Start / stop / check the local MLX judge model server ON THE HOST.
#
# The judge model runs on the Mac host (Apple Metal), NOT inside the Linux
# container — Docker on macOS can't pass the GPU through. `make up` wires the
# container to reach this host server via host.docker.internal:$MODEL_PORT.
#
# Usage:
#   scripts/model-server.sh start     # start (idempotent) + wait until ready
#   scripts/model-server.sh stop      # stop a server started by this script
#   scripts/model-server.sh status    # 0 if reachable, 1 otherwise
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODEL="${GRE_TUTOR_MODEL_NAME:-mlx-community/Qwen2.5-7B-Instruct-4bit}"
PORT="${MODEL_PORT:-8090}"
PY="$ROOT/backend/.venv/bin/python"
PIDFILE="$ROOT/.model-server.pid"
LOG="$ROOT/artifacts/model-server.log"
BASE="http://127.0.0.1:${PORT}"

reachable() { curl -s --max-time 2 "${BASE}/v1/models" >/dev/null 2>&1; }

case "${1:-start}" in
  status)
    if reachable; then echo "model server: UP on ${BASE}"; exit 0
    else echo "model server: down (${BASE})"; exit 1; fi
    ;;

  stop)
    if [ -f "$PIDFILE" ]; then
      PID="$(cat "$PIDFILE")"
      if kill "$PID" 2>/dev/null; then echo "stopped model server (pid $PID)"; fi
      rm -f "$PIDFILE"
    else
      echo "no model server pidfile; nothing to stop (started outside make?)"
    fi
    ;;

  start)
    if reachable; then
      echo "model server already up on ${BASE} — reusing it"
      exit 0
    fi
    if [ ! -x "$PY" ]; then
      echo "ERROR: $PY not found. Create the venv first:" >&2
      echo "  cd backend && python3 -m venv .venv && . .venv/bin/activate && pip install -e '.[dev]'" >&2
      exit 1
    fi
    mkdir -p "$ROOT/artifacts"
    echo ">> starting MLX model server: $MODEL on ${BASE} (log: $LOG)"
    # Background it, detached from the make process.
    nohup "$PY" -m mlx_lm server --model "$MODEL" --port "$PORT" >"$LOG" 2>&1 &
    echo $! > "$PIDFILE"
    echo ">> waiting for the model to load (first run downloads/loads weights)…"
    for i in $(seq 1 60); do
      if reachable; then echo ">> model server ready on ${BASE}"; exit 0; fi
      sleep 3
    done
    echo "ERROR: model server did not become ready in ~180s. See $LOG" >&2
    exit 1
    ;;

  *)
    echo "usage: $0 {start|stop|status}" >&2; exit 2
    ;;
esac
