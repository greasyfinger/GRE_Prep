"""Deterministic OpenAPI export.

Serializes the application's OpenAPI schema to stable JSON (sorted keys,
trailing newline) so it can be committed and diffed. The frontend generates its
TypeScript types from this file, and a drift check regenerates both to fail CI
when the committed artifacts are stale.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from app.config import Settings
from app.main import create_app

# Repo-root-relative location of the committed schema.
DEFAULT_OUTPUT = Path(__file__).resolve().parents[2] / "contracts" / "openapi.json"


def build_openapi() -> dict[str, object]:
    """Return the OpenAPI schema for a deterministically-configured app."""
    # Use fixed settings so environment-dependent fields do not cause drift.
    app = create_app(Settings(env="production", _env_file=None))
    schema = app.openapi()
    return schema


def dumps(schema: dict[str, object]) -> str:
    return json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def write(output: Path = DEFAULT_OUTPUT) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(dumps(build_openapi()), encoding="utf-8")
    return output


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if argv and argv[0] == "--stdout":
        sys.stdout.write(dumps(build_openapi()))
        return 0
    output = Path(argv[0]) if argv else DEFAULT_OUTPUT
    path = write(output)
    print(f"Wrote OpenAPI schema to {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
