#!/usr/bin/env bash
# OpenAPI contract drift check.
#
# Regenerates the backend OpenAPI schema and the frontend TypeScript types,
# then fails if either differs from the committed artifacts. Run this after
# changing any API route or response model, and commit the regenerated files.
#
#   contracts/openapi.json        <- backend source of truth (committed)
#   frontend/src/api/schema.d.ts  <- generated types (committed)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON="backend/.venv/bin/python"
if [ ! -x "$PYTHON" ]; then
  PYTHON="python3"
fi

SCHEMA="contracts/openapi.json"
TYPES="frontend/src/api/schema.d.ts"

fail() {
  echo "OpenAPI drift detected: $1" >&2
  echo "Run: (cd backend && python -m app.openapi_export) && (cd frontend && npm run gen:api)" >&2
  echo "then commit the regenerated files." >&2
  exit 1
}

echo "== regenerating backend OpenAPI schema =="
tmp_schema="$(mktemp)"
trap 'rm -f "$tmp_schema"' EXIT
( cd backend && "$ROOT/$PYTHON" -m app.openapi_export --stdout ) > "$tmp_schema"

if [ ! -f "$SCHEMA" ]; then
  fail "$SCHEMA is missing"
fi
if ! diff -u "$SCHEMA" "$tmp_schema" ; then
  fail "$SCHEMA is out of date"
fi
echo "backend schema OK"

echo "== regenerating frontend API types =="
# gen:api writes in place; capture the current file, regenerate, diff, restore
# if unchanged is not needed because we compare against git-tracked content.
before="$(cat "$TYPES" 2>/dev/null || true)"
( cd frontend && npm run --silent gen:api >/dev/null )
after="$(cat "$TYPES")"
if [ "$before" != "$after" ]; then
  # Show the difference for debugging, then fail.
  printf '%s\n' "$before" > /tmp/openapi_types_before.$$
  diff -u /tmp/openapi_types_before.$$ "$TYPES" || true
  rm -f /tmp/openapi_types_before.$$
  fail "$TYPES was out of date (regeneration changed it)"
fi
echo "frontend types OK"

echo "== OpenAPI contract is in sync =="
