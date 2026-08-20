"""Tutor context builder (P4-004).

The per-request context is minimal and safe: it contains only the target word's
curated definitions and sourced enrichment, clearly partitioned by provenance.
It must NOT contain learner review history, notes, other words, secrets, or any
scheduler/progress data (docs/AGENTS.md: the LLM never owns progress; context
excludes unrelated history and secrets).
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.catalog.models import Word
from app.enrichment.pipeline import EnrichmentSources, enrich_all
from app.learning.models import Note
from app.tutor.context import PROMPT_VERSION, build_tutor_context
from sqlalchemy import select
from sqlalchemy.orm import Session

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
CATALOG = FIXTURES / "vocabulary.json"
WIKTIONARY = FIXTURES / "wiktionary.jsonl"
OEWN = FIXTURES / "oewn.json"


@pytest.fixture
def enriched(db: Session) -> Session:
    import_from_adapter(db, FileCatalogAdapter(CATALOG))
    db.commit()
    sources = EnrichmentSources.from_files(
        wiktionary_path=WIKTIONARY,
        oewn_path=OEWN,
        source_version="fixture-2026.01",
        retrieved_at=dt.datetime(2026, 1, 1, tzinfo=dt.UTC),
    )
    enrich_all(db, sources)
    db.commit()
    return db


def _word(session: Session, slug: str) -> Word:
    return session.scalars(select(Word).where(Word.slug == slug)).one()


def test_context_partitions_curated_sourced_generated(enriched: Session) -> None:
    ctx = build_tutor_context(enriched, _word(enriched, "abate").id)
    # Curated facts.
    assert ctx.word == "abate"
    assert ctx.definitions
    assert ctx.definitions[0].part_of_speech == "verb"
    # Sourced enrichment kept in its own fields (not merged with curated).
    assert ctx.etymologies
    assert any("Latin battuere" in e.text for e in ctx.etymologies)
    assert ctx.relations
    # There is no field carrying pre-generated tutor prose (the model writes it).
    assert not hasattr(ctx, "explanation")


def test_context_excludes_learner_history_and_notes(enriched: Session) -> None:
    word = _word(enriched, "abate")
    enriched.add(Note(word_id=word.id, body="secret personal note"))
    enriched.commit()

    ctx = build_tutor_context(enriched, word.id)
    serialized = ctx.model_dump_json()
    assert "secret personal note" not in serialized
    # No scheduler / review / progress fields leak into the context.
    for banned in ("reps", "lapses", "due", "idempotency", "review", "note"):
        assert banned not in serialized.lower()


def test_context_is_scoped_to_one_word(enriched: Session) -> None:
    ctx = build_tutor_context(enriched, _word(enriched, "abate").id)
    dumped = ctx.model_dump_json().lower()
    # Only the target word's data; an unrelated catalog word must not appear.
    assert "gregarious" not in dumped


def test_context_carries_source_hashes_for_citation(enriched: Session) -> None:
    ctx = build_tutor_context(enriched, _word(enriched, "abate").id)
    # Source content hashes are exposed so a generated answer can cite them.
    assert ctx.source_hashes
    assert all(len(h) == 64 for h in ctx.source_hashes)


def test_context_has_explicit_prompt_version(enriched: Session) -> None:
    ctx = build_tutor_context(enriched, _word(enriched, "abate").id)
    assert ctx.prompt_version == PROMPT_VERSION
    assert ctx.prompt_version


def test_missing_etymology_is_marked_explicitly(enriched: Session) -> None:
    # "candor" has no etymology upstream.
    ctx = build_tutor_context(enriched, _word(enriched, "candor").id)
    assert ctx.etymologies == []
    assert ctx.has_verified_etymology is False


def test_unknown_word_raises(enriched: Session) -> None:
    with pytest.raises(LookupError):
        build_tutor_context(enriched, 999999)


def test_context_render_is_deterministic_and_bounded(enriched: Session) -> None:
    ctx = build_tutor_context(enriched, _word(enriched, "abate").id)
    a = ctx.render_prompt_context()
    b = ctx.render_prompt_context()
    assert a == b
    # The rendered context is a compact string, not the entire DB.
    assert isinstance(a, str)
    assert "abate" in a
    assert len(a) < 4000
