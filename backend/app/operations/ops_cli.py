"""CLI subcommands for backup / restore / export.

Registered dynamically by ``app.cli`` (like the import/enrich CLIs). Operates on
the configured SQLite database path derived from ``GRE_DATABASE_URL``.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from app.config import get_settings
from app.operations.backup import (
    BackupError,
    RestoreError,
    build_export,
    create_backup,
    restore_backup,
    validate_archive,
)


def _database_path() -> Path:
    """Resolve the SQLite file path from the configured database URL."""
    settings = get_settings()
    url = settings.database_url
    if not settings.is_sqlite:
        raise SystemExit(f"backup/restore only supports SQLite; got {url!r}")
    # sqlite:///relative or sqlite:////absolute
    path = url.split("://", 1)[1].lstrip("/")
    if url.startswith("sqlite:////"):
        path = "/" + path
    return Path(path)


def _cmd_backup(args: argparse.Namespace) -> int:
    db = _database_path()
    try:
        manifest = create_backup(db, args.archive, include_export=not args.no_export)
    except BackupError as exc:
        print(f"backup failed: {exc}", file=sys.stderr)
        return 1
    print(f"backup written to {args.archive}")
    print(f"  schema revision: {manifest.schema_revision}")
    print(
        f"  rows: {sum(manifest.table_row_counts.values())} across "
        f"{len(manifest.table_row_counts)} tables"
    )
    return 0


def _cmd_restore(args: argparse.Namespace) -> int:
    db = _database_path()
    try:
        if args.validate_only:
            manifest = validate_archive(args.archive)
            print(f"archive is valid (schema {manifest.schema_revision})")
            return 0
        result = restore_backup(args.archive, db)
    except RestoreError as exc:
        print(f"restore failed (database left untouched): {exc}", file=sys.stderr)
        return 1
    print(f"restored {args.archive} -> {result.restored_to}")
    print(f"  rows: {sum(result.table_row_counts.values())}")
    return 0


def _cmd_export(args: argparse.Namespace) -> int:
    db = _database_path()
    if not db.exists():
        print(f"database not found: {db}", file=sys.stderr)
        return 1
    conn = sqlite3.connect(str(db))
    try:
        export = build_export(conn)
    finally:
        conn.close()
    Path(args.out).write_text(json.dumps(export, indent=2), encoding="utf-8")
    print(f"exported JSON to {args.out}")
    return 0


def register(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    backup = sub.add_parser("backup", help="Create a consistent backup archive.")
    backup.add_argument("archive", help="Output .zip archive path")
    backup.add_argument(
        "--no-export", action="store_true", help="Skip the JSON export inside the archive"
    )
    backup.set_defaults(func=_cmd_backup)

    restore = sub.add_parser("restore", help="Restore a backup archive (validated).")
    restore.add_argument("archive", help="Backup .zip archive path")
    restore.add_argument("--validate-only", action="store_true", help="Validate without restoring")
    restore.set_defaults(func=_cmd_restore)

    export = sub.add_parser("export", help="Export all data as JSON.")
    export.add_argument("out", help="Output .json path")
    export.set_defaults(func=_cmd_export)
