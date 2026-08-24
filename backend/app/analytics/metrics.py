"""Progress and confidence analytics (P5-002).

Everything here is *derived* from two owned data sources:

- scheduler state (one row per introduced word: state, stability, retrievability),
- the append-only review history (``ReviewEvent`` rows).

It never writes progress and is never the scheduler's source of truth. In
particular, **confidence** is a read-only bucketing of a card's FSRS
retrievability, computed for display; scheduling continues to run purely off the
persisted FSRS card. Metrics reconcile with review events by construction:
accuracy and activity are simple aggregates over those rows.

Empty and sparse histories are first-class: an unused catalog yields zeroed
counts and empty lists, never a divide-by-zero or a fabricated estimate.
"""

from __future__ import annotations

import datetime as dt
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from enum import StrEnum

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.analytics.calendar import local_date, resolve_timezone
from app.catalog.models import Word
from app.learning.clock import Clock, SystemClock
from app.learning.models import CardState, Rating, ReviewEvent, SchedulerState
from app.learning.scheduler import FsrsSchedulerAdapter
from app.learning.settings_service import get_or_create_settings


class ConfidenceBand(StrEnum):
    """Derived confidence buckets over FSRS retrievability.

    Bands are a display convenience, not a scheduling input. Thresholds are
    inclusive at the lower bound: high >= 0.85, medium >= 0.6, else low.
    """

    high = "high"
    medium = "medium"
    low = "low"
    unknown = "unknown"  # introduced but no retrievability estimate yet


HIGH_THRESHOLD = 0.85
MEDIUM_THRESHOLD = 0.60


def confidence_band(retrievability: float | None) -> ConfidenceBand:
    if retrievability is None:
        return ConfidenceBand.unknown
    if retrievability >= HIGH_THRESHOLD:
        return ConfidenceBand.high
    if retrievability >= MEDIUM_THRESHOLD:
        return ConfidenceBand.medium
    return ConfidenceBand.low


@dataclass(frozen=True)
class AccuracyStats:
    total: int
    correct: int

    @property
    def accuracy(self) -> float | None:
        """Fraction correct in ``[0,1]``, or ``None`` when there are no reviews.

        ``None`` (not 0.0) for an empty history keeps "no data yet" distinct
        from "answered everything wrong".
        """
        if self.total == 0:
            return None
        return self.correct / self.total


@dataclass(frozen=True)
class WeakWord:
    word_id: int
    slug: str
    word: str
    attempts: int
    incorrect: int
    lapses: int
    retrievability: float | None

    @property
    def error_rate(self) -> float:
        return self.incorrect / self.attempts if self.attempts else 0.0


@dataclass(frozen=True)
class ConfusionPair:
    """A directed pair: while reviewing ``word`` the learner erred, and this
    ``other`` word (same group) is a plausible confusable. Derived heuristically
    from co-membership in a group plus error co-occurrence in a session."""

    word_id: int
    slug: str
    other_word_id: int
    other_slug: str
    count: int


@dataclass(frozen=True)
class DailyActivity:
    day: dt.date
    reviews: int
    correct: int
    introduced: int


@dataclass(frozen=True)
class GroupCompletion:
    group_number: int
    total: int
    introduced: int
    done: int  # introduced review cards not currently due
    backlog: int = 0  # introduced words manually moved to the backlog pile

    @property
    def introduced_fraction(self) -> float:
        return self.introduced / self.total if self.total else 0.0


@dataclass(frozen=True)
class MetricsReport:
    generated_at: dt.datetime
    active_words: int
    introduced_words: int
    total_reviews: int
    overall_accuracy: AccuracyStats
    recent_accuracy: AccuracyStats
    recent_window: int
    retention_estimate: float | None  # mean retrievability over introduced cards
    confidence_distribution: dict[ConfidenceBand, int]
    weak_words: list[WeakWord] = field(default_factory=list)
    confusion_pairs: list[ConfusionPair] = field(default_factory=list)
    daily_activity: list[DailyActivity] = field(default_factory=list)
    group_completion: list[GroupCompletion] = field(default_factory=list)


class MetricsService:
    """Assembles the :class:`MetricsReport` from persisted state (read-only)."""

    def __init__(self, session: Session, clock: Clock | None = None) -> None:
        self._session = session
        self._clock = clock or SystemClock()
        self._scheduler = FsrsSchedulerAdapter(clock=self._clock)

    def _now(self) -> dt.datetime:
        return self._clock.now().astimezone(dt.UTC)

    def report(
        self,
        *,
        recent_window: int = 50,
        weak_limit: int = 10,
        confusion_limit: int = 10,
        activity_days: int = 30,
    ) -> MetricsReport:
        now = self._now()
        active_words = self._active_word_count()
        states = self._introduced_states()
        introduced = len(states)
        events = list(self._session.scalars(select(ReviewEvent).order_by(ReviewEvent.reviewed_at)))

        overall = self._accuracy(events)
        recent = self._accuracy(events[-recent_window:]) if events else AccuracyStats(0, 0)
        retention = self._retention_estimate(states, now)
        confidence = self._confidence_distribution(states, now)
        weak = self._weak_words(states, events, now, limit=weak_limit)
        confusion = self._confusion_pairs(events, limit=confusion_limit)
        activity = self._daily_activity(events, now, days=activity_days)
        groups = self._group_completion(now)

        return MetricsReport(
            generated_at=now,
            active_words=active_words,
            introduced_words=introduced,
            total_reviews=len(events),
            overall_accuracy=overall,
            recent_accuracy=recent,
            recent_window=recent_window,
            retention_estimate=retention,
            confidence_distribution=confidence,
            weak_words=weak,
            confusion_pairs=confusion,
            daily_activity=activity,
            group_completion=groups,
        )

    # --- Building blocks ------------------------------------------------------

    def _active_word_count(self) -> int:
        return (
            self._session.scalar(
                select(func.count()).select_from(Word).where(Word.is_active.is_(True))
            )
            or 0
        )

    def _introduced_states(self) -> list[SchedulerState]:
        """Scheduler states for active, introduced words (state != new)."""
        stmt = (
            select(SchedulerState)
            .join(Word, Word.id == SchedulerState.word_id)
            .where(Word.is_active.is_(True))
            .where(SchedulerState.state != CardState.new.value)
        )
        return list(self._session.scalars(stmt))

    @staticmethod
    def _accuracy(events: list[ReviewEvent]) -> AccuracyStats:
        """Accuracy over events that carry a correctness signal.

        Only events with a non-null ``is_correct`` count toward the denominator,
        so modes that don't grade (if any) never distort accuracy.
        """
        graded = [e for e in events if e.is_correct is not None]
        correct = sum(1 for e in graded if e.is_correct)
        return AccuracyStats(total=len(graded), correct=correct)

    def _retention_estimate(self, states: list[SchedulerState], now: dt.datetime) -> float | None:
        """Mean FSRS retrievability across introduced cards (None if none).

        This is the "how much am I likely retaining right now" estimate. It is
        an average over per-card forgetting curves, not a scheduler input.
        """
        values = [
            r
            for state in states
            if (r := self._scheduler.retrievability(state, at=now)) is not None
        ]
        if not values:
            return None
        return sum(values) / len(values)

    def _confidence_distribution(
        self, states: list[SchedulerState], now: dt.datetime
    ) -> dict[ConfidenceBand, int]:
        dist: dict[ConfidenceBand, int] = dict.fromkeys(ConfidenceBand, 0)
        for state in states:
            band = confidence_band(self._scheduler.retrievability(state, at=now))
            dist[band] += 1
        return dist

    def _weak_words(
        self,
        states: list[SchedulerState],
        events: list[ReviewEvent],
        now: dt.datetime,
        *,
        limit: int,
    ) -> list[WeakWord]:
        """Words with the most trouble: ranked by error rate, then lapses.

        Reconciles with events: attempts/incorrect are counted straight from the
        graded review history. Only words with at least one incorrect answer or
        a lapse qualify, so a clean history yields an empty list.
        """
        by_word_attempts: Counter[int] = Counter()
        by_word_incorrect: Counter[int] = Counter()
        for e in events:
            if e.is_correct is None:
                continue
            by_word_attempts[e.word_id] += 1
            if not e.is_correct:
                by_word_incorrect[e.word_id] += 1

        state_by_word = {s.word_id: s for s in states}
        word_rows = {
            w.id: w
            for w in self._session.scalars(
                select(Word).where(Word.id.in_(list(by_word_attempts) or [-1]))
            )
        }

        weak: list[WeakWord] = []
        for word_id, attempts in by_word_attempts.items():
            incorrect = by_word_incorrect.get(word_id, 0)
            state = state_by_word.get(word_id)
            lapses = state.lapses if state else 0
            if incorrect == 0 and lapses == 0:
                continue
            word = word_rows.get(word_id)
            if word is None:
                continue
            weak.append(
                WeakWord(
                    word_id=word_id,
                    slug=word.slug,
                    word=word.word,
                    attempts=attempts,
                    incorrect=incorrect,
                    lapses=lapses,
                    retrievability=(
                        self._scheduler.retrievability(state, at=now) if state else None
                    ),
                )
            )
        weak.sort(key=lambda w: (w.error_rate, w.lapses, w.incorrect), reverse=True)
        return weak[:limit]

    def _confusion_pairs(self, events: list[ReviewEvent], *, limit: int) -> list[ConfusionPair]:
        """Heuristic confusion pairs from same-group errors in a session.

        When two words in the *same catalog group* are both answered
        incorrectly within one study session, they are plausibly confused with
        each other. We count such unordered co-occurrences and surface the most
        frequent. This is explicitly a heuristic, not a claim of causation, and
        it is derived entirely from review events + catalog grouping.
        """
        # Gather incorrect events grouped by session, with each word's group.
        incorrect = [e for e in events if e.is_correct is False and e.session_id is not None]
        if not incorrect:
            return []
        word_ids = {e.word_id for e in incorrect}
        words = {
            w.id: w for w in self._session.scalars(select(Word).where(Word.id.in_(list(word_ids))))
        }
        by_session: dict[int, list[ReviewEvent]] = defaultdict(list)
        for e in incorrect:
            assert e.session_id is not None
            by_session[e.session_id].append(e)

        pair_counts: Counter[tuple[int, int]] = Counter()
        for session_events in by_session.values():
            # Unique words erred in this session.
            erred = sorted({e.word_id for e in session_events})
            for i in range(len(erred)):
                for j in range(i + 1, len(erred)):
                    a, b = erred[i], erred[j]
                    wa, wb = words.get(a), words.get(b)
                    if wa is None or wb is None:
                        continue
                    # Same group => plausible confusable.
                    if wa.group_number == wb.group_number:
                        pair_counts[(a, b)] += 1

        pairs: list[ConfusionPair] = []
        for (a, b), count in pair_counts.most_common(limit):
            wa, wb = words[a], words[b]
            pairs.append(
                ConfusionPair(
                    word_id=a,
                    slug=wa.slug,
                    other_word_id=b,
                    other_slug=wb.slug,
                    count=count,
                )
            )
        return pairs

    def _daily_activity(
        self, events: list[ReviewEvent], now: dt.datetime, *, days: int
    ) -> list[DailyActivity]:
        """Per-local-day review counts for the last ``days`` days (inclusive).

        Introductions are counted as the first graded event per word (state
        transition new->learning happens on the first review). Days with no
        activity are included as zero rows so a chart shows gaps honestly.
        """
        settings = get_or_create_settings(self._session)
        tz = resolve_timezone(settings.timezone)
        today = local_date(now, tz)
        start = today - dt.timedelta(days=days - 1)

        reviews_by_day: Counter[dt.date] = Counter()
        correct_by_day: Counter[dt.date] = Counter()
        introduced_by_day: Counter[dt.date] = Counter()
        seen_words: set[int] = set()
        for e in events:
            day = local_date(e.reviewed_at, tz)
            reviews_by_day[day] += 1
            if e.is_correct:
                correct_by_day[day] += 1
            if e.word_id not in seen_words:
                seen_words.add(e.word_id)
                introduced_by_day[day] += 1

        out: list[DailyActivity] = []
        cursor = start
        while cursor <= today:
            out.append(
                DailyActivity(
                    day=cursor,
                    reviews=reviews_by_day.get(cursor, 0),
                    correct=correct_by_day.get(cursor, 0),
                    introduced=introduced_by_day.get(cursor, 0),
                )
            )
            cursor += dt.timedelta(days=1)
        return out

    def _group_completion(self, now: dt.datetime) -> list[GroupCompletion]:
        """Per-group totals, introduced count, and done (retained) count."""

        def _counts_by_group(stmt: Select[tuple[int, int]]) -> dict[int, int]:
            return {int(group): int(count) for group, count in self._session.execute(stmt).all()}

        totals = _counts_by_group(
            select(Word.group_number, func.count())
            .where(Word.is_active.is_(True))
            .group_by(Word.group_number)
        )
        introduced = _counts_by_group(
            select(Word.group_number, func.count())
            .join(SchedulerState, SchedulerState.word_id == Word.id)
            .where(Word.is_active.is_(True))
            .where(SchedulerState.state != CardState.new.value)
            .group_by(Word.group_number)
        )
        done = _counts_by_group(
            select(Word.group_number, func.count())
            .join(SchedulerState, SchedulerState.word_id == Word.id)
            .where(Word.is_active.is_(True))
            .where(SchedulerState.state == CardState.review.value)
            .where((SchedulerState.due.is_(None)) | (SchedulerState.due > now))
            .group_by(Word.group_number)
        )
        backlog = _counts_by_group(
            select(Word.group_number, func.count())
            .join(SchedulerState, SchedulerState.word_id == Word.id)
            .where(Word.is_active.is_(True))
            .where(SchedulerState.state != CardState.new.value)
            .where(SchedulerState.in_backlog.is_(True))
            .group_by(Word.group_number)
        )
        return [
            GroupCompletion(
                group_number=group,
                total=total,
                introduced=introduced.get(group, 0),
                done=done.get(group, 0),
                backlog=backlog.get(group, 0),
            )
            for group, total in sorted(totals.items())
        ]


# ``Rating`` is imported for callers that classify by rating; re-export it here
# so analytics consumers don't reach back into the learning package.
__all__ = [
    "AccuracyStats",
    "ConfidenceBand",
    "ConfusionPair",
    "DailyActivity",
    "GroupCompletion",
    "MetricsReport",
    "MetricsService",
    "Rating",
    "WeakWord",
    "confidence_band",
]
