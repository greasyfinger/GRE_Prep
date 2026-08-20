"""CLI command: import a catalog fixture/snapshot file.

Registered onto the top-level ``gre-backend`` parser (see ``app.cli``). Runs the
full acquisition -> normalize -> populate pipeline inside one transaction, so a
malformed file aborts without partial population.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.db.base import Base
from app.db.session import get_engine, get_session_factory


def register(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = sub.add_parser("import-fixture", help="Import a catalog JSON fixture/snapshot.")
    parser.add_argument("path", type=Path, help="Path to the catalog JSON file.")
    parser.add_argument(
        "--ensure-schema",
        action="store_true",
        default=True,
        help="Create tables if missing before importing (default: on).",
    )
    parser.set_defaults(func=_run)


def _run(args: argparse.Namespace) -> int:
    engine = get_engine()
    if getattr(args, "ensure_schema", True):
        # For a standalone CLI run, ensure the schema exists. In a migrated
        # deployment this is a no-op.
        Base.metadata.create_all(engine)

    adapter = FileCatalogAdapter(args.path, name="fixture")
    factory = get_session_factory()
    session = factory()
    try:
        result = import_from_adapter(session, adapter)
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    print(
        "Imported catalog: "
        f"created={result.created_words} updated={result.updated_words} "
        f"reactivated={result.reactivated_words} deactivated={result.deactivated_words} "
        f"unchanged={result.unchanged} (import_id={result.import_id})"
    )
    return 0
