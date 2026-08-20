"""Enrichment population pipeline (P4-003).

Persists normalized Wiktionary etymology/pronunciation and OEWN lexical
relations into the curated tables, keyed by a word's normalized form. The
pipeline is idempotent (re-running makes no material change), resumable (an
interruption after some words leaves committed words intact and a resume
finishes the rest), never touches learner state, and produces a coverage /
missing-data report.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.catalog.models import Etymology, LexicalRelation, Pronunciation, Word
from app.enrichment.pipeline import EnrichmentSources, enrich_all, enrichment_coverage
from app.learning.models import Note, ReviewEvent, SchedulerState
from sqlalchemy import func, select
from sqlalchemy.orm import Session

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
CATALOG = FIXTURES / "vocabulary.json"
WIKTIONARY = FIXTURES / "wiktionary.jsonl"
OEWN = FIXTURES / "oewn.json"
RETRIEVED = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)


def _sources() -> EnrichmentSources:
    return EnrichmentSources.from_files(
        wiktionary_path=WIKTIONARY,
        oewn_path=OEWN,
        source_version="fixture-2026.01",
        retrieved_at=RETRIEVED,
    )


@pytest.fixture
def seeded(db: Session) -> Session:
    import_from_adapter(db, FileCatalogAdapter(CATALOG))
    db.commit()
    return db


def test_enrich_persists_etymology_pronunciation_and_relations(seeded: Session) -> None:
    result = enrich_all(seeded, _sources())
    seeded.commit()

    abate = seeded.scalars(select(Word).where(Word.slug == "abate")).one()
    etys = seeded.scalars(select(Etymology).where(Etymology.word_id == abate.id)).all()
    assert etys, "expected etymology rows for abate"
    assert any("Latin battuere" in e.text for e in etys)
    assert all(e.license == "CC-BY-SA-4.0" for e in etys)

    prons = seeded.scalars(select(Pronunciation).where(Pronunciation.word_id == abate.id)).all()
    assert any(p.ipa == "/əˈbeɪt/" for p in prons)

    rels = seeded.scalars(select(LexicalRelation).where(LexicalRelation.word_id == abate.id)).all()
    kinds = {r.kind for r in rels}
    assert {"synonym", "hypernym"} <= kinds
    assert all(r.license == "CC-BY-4.0" for r in rels)
    assert result.words_enriched >= 1


def test_reimport_of_enrichment_is_idempotent(seeded: Session) -> None:
    enrich_all(seeded, _sources())
    seeded.commit()
    ety_count = seeded.scalar(select(func.count()).select_from(Etymology))
    rel_count = seeded.scalar(select(func.count()).select_from(LexicalRelation))
    pron_count = seeded.scalar(select(func.count()).select_from(Pronunciation))

    second = enrich_all(seeded, _sources())
    seeded.commit()
    assert seeded.scalar(select(func.count()).select_from(Etymology)) == ety_count
    assert seeded.scalar(select(func.count()).select_from(LexicalRelation)) == rel_count
    assert seeded.scalar(select(func.count()).select_from(Pronunciation)) == pron_count
    # Nothing changed on the second pass.
    assert second.words_changed == 0
    assert second.words_skipped_unchanged >= 1


def test_resume_after_interruption_completes_remaining(seeded: Session) -> None:
    # Enrich only the first word, commit (simulating an interrupted run).
    partial = enrich_all(seeded, _sources(), limit=1)
    seeded.commit()
    assert partial.words_enriched == 1
    enriched_first = seeded.scalar(select(func.count(func.distinct(Etymology.word_id))))
    assert enriched_first == 1

    # Resume: only the not-yet-enriched words are processed.
    resumed = enrich_all(seeded, _sources(), resume=True)
    seeded.commit()
    assert resumed.words_enriched >= 1
    assert resumed.words_skipped_unchanged == 0  # resume skips already-done without rehashing
    # The first word is not re-enriched (no duplicate rows).
    abate = seeded.scalars(select(Word).where(Word.slug == "abate")).one()
    etys = seeded.scalars(select(Etymology).where(Etymology.word_id == abate.id)).all()
    assert len({e.content_hash for e in etys}) == len(etys)  # no duplicates


def test_batch_size_commits_completed_words_mid_run(seeded: Session) -> None:
    # Regression: --batch-size promised resumability by committing finished
    # words mid-run. Before the fix, enrich_all ignored batch_size entirely and
    # only the caller's final commit persisted anything, so an interruption lost
    # all progress. With batch_size set, an emulated crash (rollback without a
    # final commit) after the first batch must leave that batch persisted.
    result = enrich_all(seeded, _sources(), batch_size=1)
    # Emulate an interruption: the caller's final commit never runs; instead the
    # session is rolled back. Words committed by the batch boundary must survive.
    seeded.rollback()

    persisted = seeded.scalar(select(func.count(func.distinct(Etymology.word_id))))
    assert result.words_enriched >= 2
    # At least the batches that committed before the (emulated) crash survive.
    assert persisted is not None and persisted >= 1, (
        "batch commits should persist finished words before a final commit"
    )


def test_enrichment_never_touches_learner_state(seeded: Session) -> None:
    # Give a word learner state + a note.
    word = seeded.scalars(select(Word).where(Word.slug == "abate")).one()
    seeded.add(SchedulerState(word_id=word.id, state="review", reps=3, lapses=0))
    seeded.add(Note(word_id=word.id, body="my note"))
    seeded.add(
        ReviewEvent(
            word_id=word.id,
            idempotency_key="k1",
            rating=3,
            mode="learn",
            reviewed_at=RETRIEVED,
        )
    )
    seeded.commit()

    enrich_all(seeded, _sources())
    seeded.commit()

    assert seeded.scalar(select(func.count()).select_from(ReviewEvent)) == 1
    assert seeded.scalar(select(func.count()).select_from(Note)) == 1
    state = seeded.scalars(select(SchedulerState).where(SchedulerState.word_id == word.id)).one()
    assert state.reps == 3  # untouched


def test_coverage_report_lists_missing_data(seeded: Session) -> None:
    enrich_all(seeded, _sources())
    seeded.commit()
    report = enrichment_coverage(seeded)

    assert report.total_words == 8
    assert report.with_etymology >= 1
    assert report.with_relations >= 1
    # "candor" has pronunciation but no etymology upstream -> listed as missing.
    assert "candor" in report.missing_etymology
    # A word with no OEWN entry at all would be missing relations; the report
    # is internally consistent.
    assert report.with_etymology <= report.total_words
    assert 0.0 <= report.etymology_coverage <= 1.0
    # Serializable for artifact writing.
    payload = report.to_dict()
    assert payload["total_words"] == 8
    assert "missing_etymology" in payload


def test_only_active_words_are_enriched(seeded: Session) -> None:
    # Deactivate a word; it must not receive enrichment.
    word = seeded.scalars(select(Word).where(Word.slug == "quell")).one()
    word.is_active = False
    seeded.commit()

    enrich_all(seeded, _sources())
    seeded.commit()
    rels = seeded.scalars(select(LexicalRelation).where(LexicalRelation.word_id == word.id)).all()
    assert rels == []
