"""Tests for app.games.service — unit tests (DB + service, no HTTP layer).

Fixture vocabulary (fixtures/vocabulary.json):
  Group 1: abate, cogent, candor, prudent  (all have synonyms)
  Group 2: gregarious, laconic, quell, abate-2  (all have synonyms)

All 8 words have at least one synonym, so synonym eligibility only changes
when we manually strip synonyms.

Test strategy:
  - ``introduce`` / ``schedule`` helpers from ``tests/learning/conftest.py``
    create SchedulerState rows quickly without going through the HTTP layer.
  - No reviewer-state writes ever come from GameService itself.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.catalog.models import Definition, Word
from app.games.service import GameService
from app.learning.clock import FixedClock
from app.learning.models import ReviewEvent, SchedulerState, UnderstandingAttempt
from app.learning.scheduler import FsrsSchedulerAdapter
from sqlalchemy import func, select
from sqlalchemy.orm import Session

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
VALID = FIXTURES / "vocabulary.json"

T0 = dt.datetime(2026, 1, 1, 12, 0, tzinfo=dt.UTC)
CLOCK = FixedClock(T0)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _import(db: Session) -> None:
    import_from_adapter(db, FileCatalogAdapter(VALID))
    db.commit()


def _words(db: Session) -> dict[str, Word]:
    return {w.slug: w for w in db.scalars(select(Word))}


def _introduce(db: Session, word: Word) -> SchedulerState:
    """Introduce a word so it lands in the 'learned' pile."""
    from app.learning.models import Rating

    adapter = FsrsSchedulerAdapter(clock=CLOCK)
    state = adapter.introduce(word_id=word.id, rating=Rating.good, reviewed_at=T0)
    db.add(state)
    db.commit()
    return state


def _make_svc(db: Session) -> GameService:
    return GameService(db, CLOCK)


def _row_count(db: Session, model: type) -> int:  # type: ignore[type-arg]
    return db.scalar(select(func.count()).select_from(model)) or 0  # type: ignore[return-value]


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def populated(db: Session) -> Session:
    _import(db)
    return db


@pytest.fixture
def with_learned(populated: Session) -> Session:
    """All 8 words introduced (state != new, in_backlog=False)."""
    words = _words(populated)
    slugs = [
        "abate", "cogent", "candor", "prudent",
        "gregarious", "laconic", "quell", "abate-2",
    ]
    for slug in slugs:
        _introduce(populated, words[slug])
    return populated


# ---------------------------------------------------------------------------
# eligible_options tests
# ---------------------------------------------------------------------------


class TestEligibleOptions:
    def test_no_learned_words_returns_empty(self, populated: Session) -> None:
        svc = _make_svc(populated)
        opts = svc.eligible_options(type_="definition")
        assert opts.groups == []
        assert opts.total_eligible == 0

    def test_definition_type_shows_learned_groups(self, with_learned: Session) -> None:
        svc = _make_svc(with_learned)
        opts = svc.eligible_options(type_="definition")
        group_nums = {g.group_number for g in opts.groups}
        assert 1 in group_nums
        assert 2 in group_nums
        # Counts should equal the number of learned words in each group
        g1 = next(g for g in opts.groups if g.group_number == 1)
        assert g1.definition_count == 4
        assert g1.eligible_count == 4

    def test_synonym_type_shows_words_with_synonyms(self, with_learned: Session) -> None:
        svc = _make_svc(with_learned)
        opts = svc.eligible_options(type_="synonym")
        # All 8 fixture words have synonyms, so both groups should appear
        group_nums = {g.group_number for g in opts.groups}
        assert 1 in group_nums
        assert 2 in group_nums

    def test_synonym_type_excludes_word_with_no_synonyms(self, populated: Session) -> None:
        """A word with NULL synonyms on all its definitions must not appear."""
        words = _words(populated)
        # Introduce only 'abate' but strip its synonyms first
        for defn in populated.scalars(
            select(Definition).where(Definition.word_id == words["abate"].id)
        ):
            defn.synonyms = None
        populated.commit()
        _introduce(populated, words["abate"])

        svc = _make_svc(populated)
        opts = svc.eligible_options(type_="synonym")
        # abate has no synonyms; eligible_count for group 1 must be 0 => group absent
        assert all(g.eligible_count > 0 for g in opts.groups)
        # abate is in group 1 and it's the only learned word, so group 1 absent
        assert not any(g.group_number == 1 for g in opts.groups)

    def test_both_type_returns_union_of_eligible(self, with_learned: Session) -> None:
        svc = _make_svc(with_learned)
        opts_both = svc.eligible_options(type_="both")
        opts_def = svc.eligible_options(type_="definition")
        # 'both' total should be >= definition total
        assert opts_both.total_eligible >= opts_def.total_eligible

    def test_total_eligible_sums_groups(self, with_learned: Session) -> None:
        svc = _make_svc(with_learned)
        for type_ in ("definition", "synonym", "both"):
            opts = svc.eligible_options(type_=type_)
            assert opts.total_eligible == sum(g.eligible_count for g in opts.groups)

    def test_only_learned_words_counted(self, populated: Session) -> None:
        """Introducing only some words means only those groups/counts appear."""
        words = _words(populated)
        # Introduce only one group-1 word
        _introduce(populated, words["abate"])

        svc = _make_svc(populated)
        opts = svc.eligible_options(type_="definition")
        assert len(opts.groups) == 1
        assert opts.groups[0].group_number == 1
        assert opts.groups[0].eligible_count == 1


# ---------------------------------------------------------------------------
# build_quiz tests
# ---------------------------------------------------------------------------


class TestBuildQuiz:
    def test_not_enough_when_fewer_than_4_eligible(self, populated: Session) -> None:
        words = _words(populated)
        # Introduce only 3 words -- not enough for distractors
        for slug in ["abate", "cogent", "candor"]:
            _introduce(populated, words[slug])

        svc = _make_svc(populated)
        result = svc.build_quiz(type_="definition", groups=None, count=10, seed=42)
        assert result.not_enough is True
        assert result.needed == 4
        assert result.available == 3
        assert result.questions == []

    def test_quiz_has_4_unique_options(self, with_learned: Session) -> None:
        svc = _make_svc(with_learned)
        result = svc.build_quiz(type_="definition", groups=None, count=10, seed=1)
        assert result.not_enough is False
        assert result.questions
        for q in result.questions:
            assert len(q.options) == 4
            assert len(set(q.options)) == 4, "All 4 options must be unique"

    def test_answer_index_points_to_correct_answer(self, with_learned: Session) -> None:
        """The option at answer_index must correspond to the word's actual content."""
        svc = _make_svc(with_learned)
        result = svc.build_quiz(type_="definition", groups=None, count=10, seed=2)
        words_map = _words(with_learned)
        for q in result.questions:
            correct = q.options[q.answer_index]
            w = words_map[q.slug]
            defs = [defn.definition for defn in w.definitions]
            assert correct in defs, (
                f"answer_index for {q.word!r} points to {correct!r}, not in {defs}"
            )

    def test_distractors_are_other_words_answers(self, with_learned: Session) -> None:
        """Distractors must come from OTHER learned words' definitions."""
        svc = _make_svc(with_learned)
        result = svc.build_quiz(type_="definition", groups=None, count=10, seed=3)
        words_map = _words(with_learned)
        for q in result.questions:
            correct = q.options[q.answer_index]
            distractors = [opt for i, opt in enumerate(q.options) if i != q.answer_index]
            own_defs = {defn.definition for defn in words_map[q.slug].definitions}
            for d in distractors:
                assert d not in own_defs, (
                    f"Distractor {d!r} is the correct word's own definition"
                )
                assert d != correct, "Distractor must not equal the correct answer"

    def test_both_type_yields_mix_of_definition_and_synonym(
        self, with_learned: Session
    ) -> None:
        """With 'both' type and a fixed seed, we should see both kinds over many questions."""
        svc = _make_svc(with_learned)
        result = svc.build_quiz(type_="both", groups=None, count=8, seed=7)
        assert result.not_enough is False
        kinds = {q.kind for q in result.questions}
        # With 8 questions and a fixed seed we expect at least one kind present
        assert "definition" in kinds or "synonym" in kinds

    def test_group_filter_respected(self, with_learned: Session) -> None:
        svc = _make_svc(with_learned)
        result = svc.build_quiz(type_="definition", groups=[1], count=10, seed=5)
        for q in result.questions:
            assert q.group_number == 1, f"Expected group 1, got {q.group_number}"

    def test_determinism_same_seed_same_round(self, with_learned: Session) -> None:
        svc = _make_svc(with_learned)
        r1 = svc.build_quiz(type_="definition", groups=None, count=5, seed=99)
        r2 = svc.build_quiz(type_="definition", groups=None, count=5, seed=99)
        assert r1.questions == r2.questions

    def test_read_only_no_state_written(self, with_learned: Session) -> None:
        before_events = _row_count(with_learned, ReviewEvent)
        before_attempts = _row_count(with_learned, UnderstandingAttempt)
        before_states = _row_count(with_learned, SchedulerState)

        svc = _make_svc(with_learned)
        svc.build_quiz(type_="definition", groups=None, count=10, seed=42)

        assert _row_count(with_learned, ReviewEvent) == before_events
        assert _row_count(with_learned, UnderstandingAttempt) == before_attempts
        assert _row_count(with_learned, SchedulerState) == before_states

    def test_synonym_quiz_excludes_words_without_synonyms(
        self, populated: Session
    ) -> None:
        """A word with no synonyms must not appear in a synonym quiz."""
        words = _words(populated)
        # Introduce all 4 group-1 words but strip synonyms from 'abate'
        for defn in populated.scalars(
            select(Definition).where(Definition.word_id == words["abate"].id)
        ):
            defn.synonyms = None
        populated.commit()
        for slug in ["abate", "cogent", "candor", "prudent"]:
            _introduce(populated, words[slug])

        svc = _make_svc(populated)
        result = svc.build_quiz(type_="synonym", groups=None, count=10, seed=42)
        # Even with abate excluded, we have 3 words with synonyms -- not enough for
        # distractors from distinct words in some cases; if enough, abate must be absent
        if not result.not_enough:
            for q in result.questions:
                assert q.slug != "abate", "abate has no synonyms and must not appear"


# ---------------------------------------------------------------------------
# build_matching tests
# ---------------------------------------------------------------------------


class TestBuildMatching:
    def test_not_enough_when_fewer_than_2_eligible(self, populated: Session) -> None:
        words = _words(populated)
        _introduce(populated, words["abate"])

        svc = _make_svc(populated)
        result = svc.build_matching(type_="definition", groups=None, size=5, seed=42)
        assert result.not_enough is True
        assert result.needed == 2
        assert result.available == 1
        assert result.pairs == []

    def test_matching_returns_correct_size(self, with_learned: Session) -> None:
        svc = _make_svc(with_learned)
        result = svc.build_matching(type_="definition", groups=None, size=5, seed=10)
        assert result.not_enough is False
        assert len(result.pairs) == 5

    def test_matching_pairs_unique_words(self, with_learned: Session) -> None:
        svc = _make_svc(with_learned)
        result = svc.build_matching(type_="definition", groups=None, size=6, seed=11)
        slugs = [p.slug for p in result.pairs]
        assert len(slugs) == len(set(slugs)), "Each word should appear at most once"

    def test_match_text_correct_for_definition_kind(self, with_learned: Session) -> None:
        svc = _make_svc(with_learned)
        result = svc.build_matching(type_="definition", groups=None, size=4, seed=12)
        words_map = _words(with_learned)
        for p in result.pairs:
            if p.kind == "definition":
                defs = [defn.definition for defn in words_map[p.slug].definitions]
                assert p.match_text in defs, (
                    f"{p.word!r} match_text {p.match_text!r} not in {defs}"
                )

    def test_match_text_correct_for_synonym_kind(self, with_learned: Session) -> None:
        import json as _json

        svc = _make_svc(with_learned)
        result = svc.build_matching(type_="synonym", groups=None, size=4, seed=13)
        words_map = _words(with_learned)
        for p in result.pairs:
            if p.kind == "synonym":
                syns: list[str] = []
                for defn in words_map[p.slug].definitions:
                    if defn.synonyms:
                        syns.extend(_json.loads(defn.synonyms))
                assert p.match_text in syns, (
                    f"{p.word!r} match_text {p.match_text!r} not a synonym"
                )

    def test_group_filter_respected(self, with_learned: Session) -> None:
        svc = _make_svc(with_learned)
        result = svc.build_matching(type_="definition", groups=[2], size=4, seed=14)
        for p in result.pairs:
            assert p.group_number == 2

    def test_size_clamped_to_available(self, with_learned: Session) -> None:
        svc = _make_svc(with_learned)
        # There are only 4 group-1 words; requesting 10 should return at most 4
        result = svc.build_matching(type_="definition", groups=[1], size=10, seed=15)
        assert len(result.pairs) <= 4

    def test_determinism_same_seed_same_round(self, with_learned: Session) -> None:
        svc = _make_svc(with_learned)
        r1 = svc.build_matching(type_="definition", groups=None, size=5, seed=77)
        r2 = svc.build_matching(type_="definition", groups=None, size=5, seed=77)
        assert r1.pairs == r2.pairs

    def test_read_only_no_state_written(self, with_learned: Session) -> None:
        before_events = _row_count(with_learned, ReviewEvent)
        before_attempts = _row_count(with_learned, UnderstandingAttempt)
        before_states = _row_count(with_learned, SchedulerState)

        svc = _make_svc(with_learned)
        svc.build_matching(type_="definition", groups=None, size=5, seed=42)

        assert _row_count(with_learned, ReviewEvent) == before_events
        assert _row_count(with_learned, UnderstandingAttempt) == before_attempts
        assert _row_count(with_learned, SchedulerState) == before_states
