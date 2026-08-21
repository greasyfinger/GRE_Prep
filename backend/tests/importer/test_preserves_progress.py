"""Invariant: catalog reimport never erases learner state.

Imports the fixture, records learner state (scheduler state, an append-only
review event, and a note) against a word, then reimports the catalog — both an
identical snapshot and a reduced one that deactivates words — and asserts every
learner row survives unchanged.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.catalog.models import Word
from app.learning.models import (
    Note,
    Rating,
    ReviewEvent,
    SchedulerState,
    UnderstandingAttempt,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
VALID = FIXTURES / "vocabulary.json"
UTC = dt.UTC


def _import(db: Session, path: Path) -> None:
    import_from_adapter(db, FileCatalogAdapter(path))
    db.commit()


def _attach_learner_state(db: Session, word: Word) -> tuple[int, int, int, int]:
    state = SchedulerState(
        word_id=word.id,
        state="review",
        due=dt.datetime(2026, 2, 1, tzinfo=UTC),
        stability=5.0,
        difficulty=5.0,
        reps=3,
        introduced_at=dt.datetime(2026, 1, 1, tzinfo=UTC),
        algorithm="fsrs",
        algorithm_version="4.1.2",
    )
    db.add(state)
    db.flush()
    review = ReviewEvent(
        word_id=word.id,
        scheduler_state_id=state.id,
        idempotency_key="review-1",
        rating=Rating.good.value,
        mode="recall",
        reviewed_at=dt.datetime(2026, 1, 15, tzinfo=UTC),
    )
    note = Note(word_id=word.id, body="remember: think of ebb tide")
    db.add_all([review, note])
    db.flush()
    attempt = UnderstandingAttempt(
        word_id=word.id,
        review_event_id=review.id,
        idempotency_key="attempt-preserve-1",
        understanding_text="to lessen or die down",
        judge_grade=Rating.good.value,
        graded=True,
        correction="",
        confidence=0.9,
        judge_model="fake",
        judge_prompt_version="judge-prompt-1",
        judge_schema_version="judge-schema-1",
        judge_rubric_version="judge-rubric-1",
        reviewed_at=dt.datetime(2026, 1, 15, tzinfo=UTC),
    )
    db.add(attempt)
    db.commit()
    return state.id, review.id, note.id, attempt.id


def test_reimport_preserves_learner_state(db: Session) -> None:
    _import(db, VALID)
    word = db.scalars(select(Word).where(Word.slug == "abate")).one()
    word_id = word.id
    state_id, review_id, note_id, attempt_id = _attach_learner_state(db, word)

    # Re-import the identical catalog snapshot.
    _import(db, VALID)
    db.expire_all()

    # Learner rows are all still present and unchanged.
    state = db.get(SchedulerState, state_id)
    review = db.get(ReviewEvent, review_id)
    note = db.get(Note, note_id)
    attempt = db.get(UnderstandingAttempt, attempt_id)
    assert state is not None and state.word_id == word_id
    assert state.reps == 3 and state.stability == 5.0
    assert review is not None and review.rating == Rating.good.value
    assert note is not None and note.body == "remember: think of ebb tide"
    assert attempt is not None and attempt.word_id == word_id
    assert attempt.judge_grade == Rating.good.value
    assert attempt.review_event_id == review_id
    assert db.scalar(select(func.count()).select_from(ReviewEvent)) == 1
    assert db.scalar(select(func.count()).select_from(UnderstandingAttempt)) == 1


def test_reduced_reimport_deactivates_but_preserves_learner_state(
    db: Session, tmp_path: Path
) -> None:
    _import(db, VALID)
    # Attach state to a group-2 word that the reduced snapshot will drop.
    word = db.scalars(select(Word).where(Word.slug == "gregarious")).one()
    word_id = word.id
    state_id, review_id, note_id, attempt_id = _attach_learner_state(db, word)

    # Reduced snapshot keeps only group 1.
    doc = json.loads(VALID.read_text())
    reduced_doc = {
        "provenance": {**doc["provenance"], "source_version": "reduced"},
        "words": [w for w in doc["words"] if w["group"] == 1],
    }
    reduced = tmp_path / "reduced.json"
    reduced.write_text(json.dumps(reduced_doc))
    _import(db, reduced)
    db.expire_all()

    # The word is deactivated but NOT deleted; learner rows survive intact.
    word = db.get(Word, word_id)
    assert word is not None
    assert word.is_active is False
    assert db.get(SchedulerState, state_id) is not None
    assert db.get(ReviewEvent, review_id) is not None
    assert db.get(Note, note_id) is not None
    assert db.get(UnderstandingAttempt, attempt_id) is not None
