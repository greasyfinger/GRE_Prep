"""Consistent SQLite backup, JSON export, and validated restore.

Design (docs/VALIDATION.md -> Operational, AGENTS.md invariants):

- **Backup** uses SQLite's online backup API (``sqlite3.Connection.backup``) to
  copy a *transactionally consistent* snapshot even while the app writes. The
  snapshot plus a manifest (schema revision, per-file SHA-256, table row counts,
  UTC creation time, app/schema version) are packed into a single ``.zip``.
- **Export** additionally writes a human-inspectable JSON dump of learner +
  catalog rows so data is portable and auditable independent of the binary DB.
- **Restore** validates the archive *before* touching the live database:
  manifest present and parseable, embedded schema revision matches the app's
  expected head, ``PRAGMA integrity_check`` passes, and the stored checksum
  matches. Only then is the live file atomically replaced (temp file + rename),
  so a corrupt/incompatible backup fails safely with the original intact.

Restore never merges; it replaces. Because the archive is a full snapshot of the
owned database, catalog links, learner progress, and append-only history are all
reproduced together.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import shutil
import sqlite3
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from app import __version__

# Names inside the archive.
DB_MEMBER = "database.sqlite3"
MANIFEST_MEMBER = "manifest.json"
EXPORT_MEMBER = "export.json"

MANIFEST_FORMAT = 1


class BackupError(RuntimeError):
    """A backup could not be produced."""


class RestoreError(RuntimeError):
    """A backup archive is invalid, corrupt, or incompatible.

    Raised *before* any change to the live database, so the original is always
    left intact when this is raised.
    """


@dataclass(frozen=True)
class BackupManifest:
    format: int
    created_at: str  # ISO-8601 UTC
    app_version: str
    schema_revision: str
    database_sha256: str
    table_row_counts: dict[str, int] = field(default_factory=dict)

    def to_json(self) -> str:
        return json.dumps(
            {
                "format": self.format,
                "created_at": self.created_at,
                "app_version": self.app_version,
                "schema_revision": self.schema_revision,
                "database_sha256": self.database_sha256,
                "table_row_counts": self.table_row_counts,
            },
            indent=2,
            sort_keys=True,
        )

    @classmethod
    def from_mapping(cls, data: dict[str, object]) -> BackupManifest:
        try:
            raw_counts = data.get("table_row_counts", {})
            if not isinstance(raw_counts, dict):
                raise TypeError("table_row_counts must be an object")
            counts = {str(k): int(v) for k, v in raw_counts.items()}
            return cls(
                format=int(data["format"]),  # type: ignore[call-overload]
                created_at=str(data["created_at"]),
                app_version=str(data["app_version"]),
                schema_revision=str(data["schema_revision"]),
                database_sha256=str(data["database_sha256"]),
                table_row_counts=counts,
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise RestoreError(f"malformed backup manifest: {exc}") from exc


# --- helpers -----------------------------------------------------------------


def _now_iso(now: dt.datetime | None = None) -> str:
    instant = (now or dt.datetime.now(dt.UTC)).astimezone(dt.UTC)
    return instant.isoformat()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _schema_revision(conn: sqlite3.Connection) -> str:
    """Read the Alembic revision stamped in the database, or '' if unstamped."""
    try:
        row = conn.execute("SELECT version_num FROM alembic_version").fetchone()
    except sqlite3.OperationalError:
        return ""
    return str(row[0]) if row else ""


def _table_names(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()
    return [r[0] for r in rows]


def _row_counts(conn: sqlite3.Connection) -> dict[str, int]:
    counts: dict[str, int] = {}
    for name in _table_names(conn):
        # Table names come from sqlite_master, not user input.
        counts[name] = conn.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
    return counts


def _consistent_snapshot(source_db: Path, dest_db: Path) -> None:
    """Copy ``source_db`` to ``dest_db`` via SQLite's online backup API.

    This is consistent under concurrent writes (unlike a raw file copy, which
    can capture a torn WAL state).
    """
    src = sqlite3.connect(str(source_db))
    try:
        dst = sqlite3.connect(str(dest_db))
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()


def expected_schema_revision() -> str:
    """The Alembic head revision this app build expects.

    Read from the migration scripts so it tracks the code, not a hardcoded
    string. Falls back to empty (skip the check) if Alembic is unavailable.
    """
    try:
        from alembic.config import Config
        from alembic.script import ScriptDirectory

        backend_root = Path(__file__).resolve().parents[2]
        cfg = Config(str(backend_root / "alembic.ini"))
        cfg.set_main_option("script_location", str(backend_root / "alembic"))
        head = ScriptDirectory.from_config(cfg).get_current_head()
        return head or ""
    except Exception:  # pragma: no cover - alembic always present in this app
        return ""


# --- export ------------------------------------------------------------------


def build_export(conn: sqlite3.Connection) -> dict[str, object]:
    """Produce a JSON-serializable dump of every table (portable, auditable).

    Rows are emitted as column->value maps. This is a faithful copy of the
    stored data, including provenance columns, so an exported archive can be
    inspected or migrated without the binary SQLite file.
    """
    conn.row_factory = sqlite3.Row
    tables: dict[str, list[dict[str, object]]] = {}
    for name in _table_names(conn):
        rows = conn.execute(f'SELECT * FROM "{name}"').fetchall()
        tables[name] = [dict(row) for row in rows]
    return {
        "format": MANIFEST_FORMAT,
        "exported_at": _now_iso(),
        "app_version": __version__,
        "schema_revision": _schema_revision(conn),
        "tables": tables,
    }


# --- backup ------------------------------------------------------------------


def create_backup(
    database_path: str | Path,
    archive_path: str | Path,
    *,
    include_export: bool = True,
    now: dt.datetime | None = None,
) -> BackupManifest:
    """Create a consistent backup archive of ``database_path`` at ``archive_path``.

    Returns the manifest describing the snapshot. The archive is a zip with the
    consistent SQLite snapshot, a manifest, and (optionally) a JSON export.
    """
    database_path = Path(database_path)
    archive_path = Path(archive_path)
    if not database_path.exists():
        raise BackupError(f"database not found: {database_path}")

    with tempfile.TemporaryDirectory() as tmp:
        snapshot = Path(tmp) / DB_MEMBER
        _consistent_snapshot(database_path, snapshot)

        snap_conn = sqlite3.connect(str(snapshot))
        try:
            revision = _schema_revision(snap_conn)
            counts = _row_counts(snap_conn)
            export_blob = json.dumps(build_export(snap_conn)) if include_export else None
        finally:
            snap_conn.close()

        manifest = BackupManifest(
            format=MANIFEST_FORMAT,
            created_at=_now_iso(now),
            app_version=__version__,
            schema_revision=revision,
            database_sha256=_sha256_file(snapshot),
            table_row_counts=counts,
        )

        archive_path.parent.mkdir(parents=True, exist_ok=True)
        # Write to a temp file then rename so a partial write never masquerades
        # as a valid archive.
        tmp_archive = archive_path.with_suffix(archive_path.suffix + ".tmp")
        with zipfile.ZipFile(tmp_archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(snapshot, DB_MEMBER)
            zf.writestr(MANIFEST_MEMBER, manifest.to_json())
            if export_blob is not None:
                zf.writestr(EXPORT_MEMBER, export_blob)
        tmp_archive.replace(archive_path)

    return manifest


# --- restore -----------------------------------------------------------------


@dataclass(frozen=True)
class RestoreResult:
    manifest: BackupManifest
    restored_to: str
    table_row_counts: dict[str, int]


def _read_manifest(zf: zipfile.ZipFile) -> BackupManifest:
    try:
        raw = zf.read(MANIFEST_MEMBER)
    except KeyError as exc:
        raise RestoreError("backup archive is missing its manifest") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RestoreError(f"backup manifest is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise RestoreError("backup manifest is not an object")
    return BackupManifest.from_mapping(data)


def validate_archive(
    archive_path: str | Path, *, expected_revision: str | None = None
) -> BackupManifest:
    """Validate a backup archive without modifying anything.

    Checks: it is a readable zip; the manifest parses; the embedded schema
    revision matches the expected head (when provided/known); the snapshot's
    checksum matches the manifest; and ``PRAGMA integrity_check`` passes on the
    snapshot. Raises :class:`RestoreError` on any failure.
    """
    archive_path = Path(archive_path)
    if not archive_path.exists():
        raise RestoreError(f"backup archive not found: {archive_path}")
    if not zipfile.is_zipfile(archive_path):
        raise RestoreError("backup archive is not a valid zip file")

    with zipfile.ZipFile(archive_path) as zf:
        manifest = _read_manifest(zf)
        if manifest.format != MANIFEST_FORMAT:
            raise RestoreError(
                f"unsupported backup format {manifest.format} "
                f"(this build supports {MANIFEST_FORMAT})"
            )
        expected = (
            expected_revision if expected_revision is not None else expected_schema_revision()
        )
        if expected and manifest.schema_revision and manifest.schema_revision != expected:
            raise RestoreError(
                f"incompatible schema revision {manifest.schema_revision!r}; "
                f"this build expects {expected!r}"
            )
        try:
            names = zf.namelist()
        except Exception as exc:  # pragma: no cover - defensive
            raise RestoreError(f"cannot read backup archive: {exc}") from exc
        if DB_MEMBER not in names:
            raise RestoreError("backup archive is missing its database snapshot")

        with tempfile.TemporaryDirectory() as tmp:
            extracted = Path(tmp) / DB_MEMBER
            with zf.open(DB_MEMBER) as member, extracted.open("wb") as out:
                shutil.copyfileobj(member, out)

            checksum = _sha256_file(extracted)
            if checksum != manifest.database_sha256:
                raise RestoreError("backup checksum mismatch (archive is corrupt or tampered with)")
            _integrity_check(extracted)

    return manifest


def _integrity_check(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        result = conn.execute("PRAGMA integrity_check").fetchone()
    except sqlite3.DatabaseError as exc:
        raise RestoreError(f"backup database is unreadable: {exc}") from exc
    finally:
        conn.close()
    if not result or result[0] != "ok":
        raise RestoreError(f"backup database failed integrity check: {result}")


def restore_backup(
    archive_path: str | Path,
    database_path: str | Path,
    *,
    expected_revision: str | None = None,
) -> RestoreResult:
    """Restore a validated backup, atomically replacing ``database_path``.

    The archive is fully validated first; only then is the live database file
    atomically replaced. On any validation failure the live database is left
    untouched. Sidecar WAL/SHM files are removed so the restored file is read
    cleanly on next open.
    """
    archive_path = Path(archive_path)
    database_path = Path(database_path)
    manifest = validate_archive(archive_path, expected_revision=expected_revision)

    database_path.parent.mkdir(parents=True, exist_ok=True)
    staged = database_path.with_suffix(database_path.suffix + ".restore-tmp")
    with (
        zipfile.ZipFile(archive_path) as zf,
        zf.open(DB_MEMBER) as member,
        staged.open("wb") as out,
    ):
        shutil.copyfileobj(member, out)

    # Validate the staged copy once more, then atomically swap it in.
    _integrity_check(staged)
    staged.replace(database_path)
    # Remove stale WAL/SHM sidecars from the previous database so the restored
    # snapshot is not shadowed by leftover journal state.
    for suffix in ("-wal", "-shm"):
        sidecar = Path(str(database_path) + suffix)
        if sidecar.exists():
            sidecar.unlink()

    conn = sqlite3.connect(str(database_path))
    try:
        counts = _row_counts(conn)
    finally:
        conn.close()

    return RestoreResult(manifest=manifest, restored_to=str(database_path), table_row_counts=counts)
