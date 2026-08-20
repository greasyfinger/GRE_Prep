"""Derived-pile tests: consistency, membership, and count integrity."""

from __future__ import annotations

import datetime as dt

from app.learning.clock import FixedClock
from app.learning.models import CardState, Rating
from app.learning.piles import Pile, PileService
from sqlalchemy.orm import Session

from .conftest import introduce, schedule, words_by_slug

UTC = dt.UTC
T0 = dt.datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def test_all_new_words_are_not_done(populated: Session) -> None:
    svc = PileService(populated, clock=FixedClock(T0))
    counts = svc.counts()
    # 8 active words in the fixture, none introduced yet.
    assert counts.not_done == 8
    assert counts.revision == 0
    assert counts.done == 0
    assert counts.total == 8


def test_piles_are_mutually_exclusive_and_exhaustive(populated: Session) -> None:
    words = words_by_slug(populated)
    # Introduce one word with Good far in the past so it is a Done review card.
    introduce(populated, words["abate"], Rating.easy, at=T0 - dt.timedelta(days=1))
    # Introduce one word with Again so it is learning -> Revision.
    introduce(populated, words["cogent"], Rating.again, at=T0)

    svc = PileService(populated, clock=FixedClock(T0))
    counts = svc.counts()

    # Every active word appears in exactly one pile.
    assert counts.total == 8
    not_done = {w.id for w in svc.list_pile(Pile.not_done)}
    revision = {w.id for w in svc.list_pile(Pile.revision)}
    done = {w.id for w in svc.list_pile(Pile.done)}
    assert not (not_done & revision)
    assert not (revision & done)
    assert not (not_done & done)
    assert len(not_done) + len(revision) + len(done) == 8
    assert len(not_done) == counts.not_done
    assert len(revision) == counts.revision
    assert len(done) == counts.done


def test_learning_item_is_in_revision(populated: Session) -> None:
    words = words_by_slug(populated)
    introduce(populated, words["quell"], Rating.again, at=T0)
    svc = PileService(populated, clock=FixedClock(T0))
    revision_slugs = {w.slug for w in svc.list_pile(Pile.revision)}
    assert "quell" in revision_slugs


def test_overdue_review_moves_from_done_to_revision(populated: Session) -> None:
    words = words_by_slug(populated)
    state = introduce(populated, words["candor"], Rating.easy, at=T0)
    assert state.due is not None

    # Before due: it is Done.
    before = PileService(populated, clock=FixedClock(T0))
    assert {w.slug for w in before.list_pile(Pile.done)} == {"candor"}
    assert before.counts().overdue == 0

    # After due: it becomes Revision and is counted as overdue.
    after_instant = state.due + dt.timedelta(days=1)
    after = PileService(populated, clock=FixedClock(after_instant))
    assert {w.slug for w in after.list_pile(Pile.revision)} == {"candor"}
    assert after.counts().overdue == 1


def test_display_limit_never_hides_overdue_counts(populated: Session) -> None:
    words = words_by_slug(populated)
    # Make several words overdue via explicit scheduling.
    for slug in ("abate", "cogent", "candor", "prudent"):
        schedule(
            populated,
            words[slug],
            state=CardState.review.value,
            due=T0 - dt.timedelta(days=10),
        )

    svc = PileService(populated, clock=FixedClock(T0))
    counts = svc.counts()
    # All four are overdue and counted, even though we only display two.
    assert counts.overdue == 4
    assert counts.revision == 4
    limited = svc.list_pile(Pile.revision, limit=2)
    assert len(limited) == 2
    # The count is unaffected by the display limit.
    assert svc.counts().overdue == 4
