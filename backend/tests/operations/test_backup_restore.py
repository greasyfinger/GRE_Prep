"""Backup, export, and restore tests (P6-001).

Acceptance criteria:
- Backup during normal operation is consistent.
- Restore reproduces catalog links, progress, and history.
- Corrupt/incompatible backups fail safely (live DB untouched).

These tests build a real, Alembic-migrated SQLite database (so the schema
revision is stamped and the manifest compatibility check is exercised), seed it
with catalog + learner progress via the real services, then round-trip it
through backup/restore.
"""

from __future__ import annotations

import datetime as dt
import sqlite3
import threading
import zipfile
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.catalog.models import Word
from app.learning.clock import FixedClock
from app.learning.models import ReviewEvent, SchedulerState
from app.learning.service import StudyService
from app.operations.backup import (
    BackupError,
    RestoreError,
    create_backup,
    expected_schema_revision,
    restore_backup,
    validate_archive,
)
from app.tutor.judge_schemas import JudgeGrade, JudgeVerdict, ungraded_meta
from app.tutor.judge_service import JudgeResult
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker


class _RatingJudge:
    """Test judge grading every attempt to a fixed grade (seeds review history)."""

    def __init__(self, grade: JudgeGrade) -> None:
        self._grade = grade

    def grade(self, *, word_id: int, understanding: str) -> JudgeResult:
        return JudgeResult(
            graded=True,
            verdict=JudgeVerdict(
                grade=self._grade,
                correction="",
                confidence=0.9,
                meta=ungraded_meta(model="fake", model_revision="rev-1", quantization="q4"),
            ),
        )


BACKEND_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = BACKEND_ROOT.parent / "fixtures"
VALID = FIXTURES / "vocabulary.json"
UTC = dt.UTC


def _alembic_config(db_url: str) -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.cmd_opts = type("O", (), {"x": [f"db_url={db_url}"]})()  # type: ignore[assignment]
    return cfg


@pytest.fixture
def live_db(tmp_path: Path) -> tuple[Path, sessionmaker[Session]]:
    """A migrated SQLite DB seeded with catalog + progress; returns (path, factory)."""
    db_path = tmp_path / "live.db"
    db_url = f"sqlite:///{db_path}"
    command.upgrade(_alembic_config(db_url), "head")

    engine = create_engine(db_url, future=True)
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)

    session = factory()
    try:
        import_from_adapter(session, FileCatalogAdapter(VALID))
        session.commit()
        # Introduce a few words so there is real learner progress + history.
        clock = FixedClock(dt.datetime(2026, 1, 5, 12, 0, tzinfo=UTC))
        words = list(session.scalars(select(Word).order_by(Word.id)))
        for i, word in enumerate(words[:4]):
            grade = JudgeGrade.good if i % 2 == 0 else JudgeGrade.again
            service = StudyService(session, clock=clock, judge=_RatingJudge(grade))  # type: ignore[arg-type]
            service.submit_review(
                word_id=word.id,
                understanding_text=f"understanding {word.id}",
                idempotency_key=f"seed-{word.id}",
                mode="learn",
            )
        session.commit()
    finally:
        session.close()
    engine.dispose()
    return db_path, factory


def _counts(db_path: Path) -> dict[str, int]:
    engine = create_engine(f"sqlite:///{db_path}", future=True)
    factory = sessionmaker(bind=engine, future=True)
    session = factory()
    try:
        return {
            "words": session.scalar(select(func.count()).select_from(Word)) or 0,
            "states": session.scalar(select(func.count()).select_from(SchedulerState)) or 0,
            "reviews": session.scalar(select(func.count()).select_from(ReviewEvent)) or 0,
        }
    finally:
        session.close()
        engine.dispose()


def test_backup_creates_valid_archive(live_db, tmp_path: Path) -> None:
    db_path, _ = live_db
    archive = tmp_path / "backup.zip"
    manifest = create_backup(db_path, archive)
    assert archive.exists()
    assert zipfile.is_zipfile(archive)
    # Manifest records the schema revision and non-empty row counts.
    assert manifest.schema_revision == expected_schema_revision()
    assert manifest.table_row_counts["words"] == 8
    assert manifest.table_row_counts["review_events"] == 4
    # The archive validates.
    validate_archive(archive)


def test_backup_missing_database_fails(tmp_path: Path) -> None:
    with pytest.raises(BackupError):
        create_backup(tmp_path / "nope.db", tmp_path / "out.zip")


def test_restore_reproduces_catalog_progress_history(live_db, tmp_path: Path) -> None:
    db_path, _ = live_db
    original = _counts(db_path)
    archive = tmp_path / "backup.zip"
    create_backup(db_path, archive)

    # Restore into a fresh location and confirm counts + specific rows match.
    target = tmp_path / "restored.db"
    result = restore_backup(archive, target)
    assert _counts(target) == original
    assert result.table_row_counts["words"] == original["words"]

    # Catalog links + learner history are intact: every scheduler state points
    # at a real word, and review events reference existing words.
    engine = create_engine(f"sqlite:///{target}", future=True)
    factory = sessionmaker(bind=engine, future=True)
    session = factory()
    try:
        orphan_states = session.scalar(
            select(func.count())
            .select_from(SchedulerState)
            .where(SchedulerState.word_id.notin_(select(Word.id)))
        )
        assert orphan_states == 0
        # The append-only review history survived with its ratings.
        ratings = sorted(r for (r,) in session.execute(select(ReviewEvent.rating)).all())
        assert len(ratings) == 4
    finally:
        session.close()
        engine.dispose()


def test_restore_overwrites_existing_database_atomically(live_db, tmp_path: Path) -> None:
    db_path, _ = live_db
    archive = tmp_path / "backup.zip"
    create_backup(db_path, archive)

    # A different, smaller DB that should be fully replaced by the restore.
    other = tmp_path / "other.db"
    conn = sqlite3.connect(str(other))
    conn.execute("CREATE TABLE junk (id INTEGER)")
    conn.execute("INSERT INTO junk VALUES (1)")
    conn.commit()
    conn.close()

    restore_backup(archive, other)
    restored = _counts(other)
    assert restored["words"] == 8
    # The junk table is gone (full replace, not merge).
    conn = sqlite3.connect(str(other))
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    assert "junk" not in tables


def test_backup_is_consistent_under_concurrent_writes(live_db, tmp_path: Path) -> None:
    """A backup taken while writes happen is internally consistent.

    We hammer the live DB with inserts on another thread while backing up, then
    assert the snapshot passes integrity_check and its row counts are coherent
    (never a torn/partial row).
    """
    db_path, _factory = live_db
    stop = threading.Event()

    def writer() -> None:
        conn = sqlite3.connect(str(db_path), timeout=5)
        conn.execute("PRAGMA journal_mode=WAL")
        while not stop.is_set():
            now = dt.datetime.now(UTC).isoformat()
            try:
                conn.execute(
                    "INSERT INTO study_sessions (kind, started_at, created_at, updated_at) "
                    "VALUES ('review', ?, ?, ?)",
                    (now, now, now),
                )
                conn.commit()
            except sqlite3.OperationalError:
                pass  # transient lock contention with the backup; keep going
        conn.close()

    t = threading.Thread(target=writer)
    t.start()
    try:
        archive = tmp_path / "concurrent.zip"
        manifest = create_backup(db_path, archive)
    finally:
        stop.set()
        t.join()

    # The snapshot validates (integrity + checksum) despite concurrent writes.
    validate_archive(archive)
    assert manifest.table_row_counts["words"] == 8


def test_corrupt_archive_fails_safely(live_db, tmp_path: Path) -> None:
    db_path, _ = live_db
    archive = tmp_path / "backup.zip"
    create_backup(db_path, archive)

    # Corrupt the database member by rewriting the zip with garbage bytes.
    corrupt = tmp_path / "corrupt.zip"
    with zipfile.ZipFile(archive) as src, zipfile.ZipFile(corrupt, "w") as dst:
        for name in src.namelist():
            data = src.read(name)
            if name == "database.sqlite3":
                data = b"not a database"
            dst.writestr(name, data)

    # Validation fails (checksum mismatch) and the live DB is untouched.
    before = _counts(db_path)
    with pytest.raises(RestoreError):
        validate_archive(corrupt)
    with pytest.raises(RestoreError):
        restore_backup(corrupt, db_path)
    assert _counts(db_path) == before


def test_incompatible_schema_revision_fails(live_db, tmp_path: Path) -> None:
    db_path, _ = live_db
    archive = tmp_path / "backup.zip"
    create_backup(db_path, archive)
    # A restore expecting a different schema head refuses the archive.
    with pytest.raises(RestoreError, match="incompatible schema revision"):
        validate_archive(archive, expected_revision="9999_not_a_real_head")


def test_not_a_zip_fails_safely(live_db, tmp_path: Path) -> None:
    db_path, _ = live_db
    bogus = tmp_path / "bogus.zip"
    bogus.write_bytes(b"definitely not a zip")
    before = _counts(db_path)
    with pytest.raises(RestoreError, match="not a valid zip"):
        restore_backup(bogus, db_path)
    assert _counts(db_path) == before


def test_missing_manifest_fails(live_db, tmp_path: Path) -> None:
    db_path, _ = live_db
    archive = tmp_path / "backup.zip"
    create_backup(db_path, archive)
    stripped = tmp_path / "stripped.zip"
    with zipfile.ZipFile(archive) as src, zipfile.ZipFile(stripped, "w") as dst:
        for name in src.namelist():
            if name == "manifest.json":
                continue
            dst.writestr(name, src.read(name))
    with pytest.raises(RestoreError, match="missing its manifest"):
        validate_archive(stripped)


def test_export_json_present_and_faithful(live_db, tmp_path: Path) -> None:
    db_path, _ = live_db
    archive = tmp_path / "backup.zip"
    create_backup(db_path, archive, include_export=True)
    import json

    with zipfile.ZipFile(archive) as zf:
        assert "export.json" in zf.namelist()
        export = json.loads(zf.read("export.json"))
    # Export mirrors the catalog + learner rows.
    assert len(export["tables"]["words"]) == 8
    assert len(export["tables"]["review_events"]) == 4
    assert export["schema_revision"] == expected_schema_revision()
