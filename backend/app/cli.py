"""Command-line entrypoint for the backend.

Subcommands:
- ``serve``: run the API with uvicorn using configured host/port.

Additional subcommands (e.g. ``import-fixture``) are registered by later tasks.
"""

from __future__ import annotations

import argparse
import importlib
from collections.abc import Sequence

from app.config import get_settings


def _cmd_serve(_args: argparse.Namespace) -> int:
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.env == "development",
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gre-backend", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="Run the API server (uvicorn).")
    serve.set_defaults(func=_cmd_serve)

    _register_optional_commands(sub)
    return parser


def _register_optional_commands(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Register commands provided by other modules if they are present.

    Later tasks add subcommands (e.g. ``import-fixture``) in their own modules.
    They are discovered dynamically so this scaffold does not statically depend
    on modules that arrive later.
    """
    for module_name in (
        "app.catalog.import_cli",
        "app.enrichment.enrich_cli",
        "app.operations.ops_cli",
    ):
        try:
            module = importlib.import_module(module_name)
        except ImportError:
            continue
        register = getattr(module, "register", None)
        if callable(register):
            register(sub)


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    result = args.func(args)
    return int(result or 0)


if __name__ == "__main__":
    raise SystemExit(main())
