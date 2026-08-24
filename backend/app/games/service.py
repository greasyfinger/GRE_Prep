"""Games service: deterministic Quiz and Matching rounds from learned words.

All methods are **read-only** — no scheduler state, review events, or
understanding attempts are ever written. The RNG is a locally-seeded
``random.Random`` instance; the global ``random`` module is never used.

Pool definition (mirrors ``_learned_query`` in ``app.learning.piles``):
    active AND introduced (state != new) AND in_backlog == False.

Eligibility by type:
- ``definition``: word must have at least one Definition row.
- ``synonym``: word must have at least one non-empty synonym on any Definition.
- ``both``: per item randomly pick definition or synonym; word is eligible if
  it satisfies at least one of the above (i.e. always true if it has a def).

Distractors for quiz questions are drawn from OTHER words' same-kind answers,
unique, never equal to the correct answer.
"""

from __future__ import annotations

import json
import random as _random_module
from dataclasses import dataclass
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog.models import Definition, Word
from app.learning.clock import Clock, SystemClock
from app.learning.piles import _learned_query

# ---------------------------------------------------------------------------
# Domain types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class GameGroupOption:
    """Eligible learned-word counts for one group."""

    group_number: int
    definition_count: int
    synonym_count: int
    eligible_count: int


@dataclass(frozen=True)
class GameOptions:
    """All eligible groups for a given game type."""

    groups: list[GameGroupOption]

    @property
    def total_eligible(self) -> int:
        return sum(g.eligible_count for g in self.groups)


@dataclass(frozen=True)
class QuizQuestion:
    """One multiple-choice quiz question."""

    word: str
    slug: str
    kind: str  # "definition" | "synonym"
    prompt: str
    options: list[str]  # exactly 4, shuffled
    answer_index: int  # index into ``options`` of the correct answer
    group_number: int


@dataclass(frozen=True)
class QuizRound:
    """A full quiz round (may be empty when not_enough=True)."""

    questions: list[QuizQuestion]
    not_enough: bool = False
    needed: int = 4
    available: int = 0


@dataclass(frozen=True)
class MatchingPair:
    """One word-meaning pair for the matching game."""

    word: str
    slug: str
    kind: str  # "definition" | "synonym"
    match_text: str
    group_number: int


@dataclass(frozen=True)
class MatchingRound:
    """A full matching round (may be empty when not_enough=True)."""

    pairs: list[MatchingPair]
    not_enough: bool = False
    needed: int = 2
    available: int = 0


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


class _WordInfo(NamedTuple):
    """Compact in-memory representation of a learned word for game building."""

    word_id: int
    word: str
    slug: str
    group_number: int
    definitions: list[str]  # non-empty definition texts
    synonyms: list[str]  # all non-empty synonyms across all definitions


def _parse_synonyms(raw: str | None) -> list[str]:
    """Parse the JSON-encoded synonym list stored in ``Definition.synonyms``."""
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except (ValueError, TypeError):
        return []
    if not isinstance(parsed, list):
        return []
    return [s for s in parsed if isinstance(s, str) and s.strip()]


def _load_pool(
    session: Session,
    *,
    groups: list[int] | None,
) -> list[_WordInfo]:
    """Load all learned words (with their definitions/synonyms) into memory.

    ``groups`` filters to those group numbers; ``None`` or empty means all.
    """
    base_stmt = _learned_query().order_by(Word.group_number, Word.id)
    if groups:
        base_stmt = base_stmt.where(Word.group_number.in_(groups))

    words: list[Word] = list(session.scalars(base_stmt))
    if not words:
        return []

    word_ids = [w.id for w in words]
    defs_stmt = (
        select(Definition)
        .where(Definition.word_id.in_(word_ids))
        .order_by(Definition.word_id, Definition.position)
    )
    defs_by_word: dict[int, list[Definition]] = {}
    for d in session.scalars(defs_stmt):
        defs_by_word.setdefault(d.word_id, []).append(d)

    result: list[_WordInfo] = []
    for w in words:
        word_defs = defs_by_word.get(w.id, [])
        definitions = [d.definition for d in word_defs if d.definition]
        synonyms = []
        for d in word_defs:
            synonyms.extend(_parse_synonyms(d.synonyms))
        result.append(
            _WordInfo(
                word_id=w.id,
                word=w.word,
                slug=w.slug,
                group_number=w.group_number,
                definitions=definitions,
                synonyms=synonyms,
            )
        )
    return result


def _is_definition_eligible(wi: _WordInfo) -> bool:
    return bool(wi.definitions)


def _is_synonym_eligible(wi: _WordInfo) -> bool:
    return bool(wi.synonyms)


def _is_eligible(wi: _WordInfo, type_: str) -> bool:
    if type_ == "definition":
        return _is_definition_eligible(wi)
    if type_ == "synonym":
        return _is_synonym_eligible(wi)
    # "both": eligible if it satisfies at least one kind
    return _is_definition_eligible(wi) or _is_synonym_eligible(wi)


def _pick_answer(wi: _WordInfo, kind: str, rng: _random_module.Random) -> str:
    """Return one answer text for ``kind`` (definition or synonym)."""
    if kind == "definition":
        return rng.choice(wi.definitions)
    # kind == "synonym"
    return rng.choice(wi.synonyms)


def _pick_kind(wi: _WordInfo, type_: str, rng: _random_module.Random) -> str:
    """Choose the concrete kind (definition or synonym) for a 'both' word."""
    if type_ == "definition":
        return "definition"
    if type_ == "synonym":
        return "synonym"
    # type_ == "both": randomly pick between available kinds
    choices: list[str] = []
    if _is_definition_eligible(wi):
        choices.append("definition")
    if _is_synonym_eligible(wi):
        choices.append("synonym")
    return rng.choice(choices)


# ---------------------------------------------------------------------------
# Public service
# ---------------------------------------------------------------------------


class GameService:
    """Build deterministic game rounds from the learner's learned word pool.

    Parameters
    ----------
    session:
        SQLAlchemy session (read-only usage; nothing is ever flushed/committed
        by this service).
    clock:
        Injected clock (unused currently; reserved for future time-gated logic
        and to match the convention of other services in this codebase).
    """

    def __init__(self, session: Session, clock: Clock | None = None) -> None:
        self._session = session
        self._clock = clock or SystemClock()

    # ------------------------------------------------------------------
    # eligible_options
    # ------------------------------------------------------------------

    def eligible_options(self, *, type_: str) -> GameOptions:
        """Return per-group eligible counts for the given type.

        Only groups with at least one eligible learned word are returned.
        """
        all_words = _load_pool(self._session, groups=None)
        by_group: dict[int, list[_WordInfo]] = {}
        for wi in all_words:
            by_group.setdefault(wi.group_number, []).append(wi)

        options: list[GameGroupOption] = []
        for gnum in sorted(by_group):
            group_words = by_group[gnum]
            def_count = sum(1 for w in group_words if _is_definition_eligible(w))
            syn_count = sum(1 for w in group_words if _is_synonym_eligible(w))
            eligible_count: int
            if type_ == "definition":
                eligible_count = def_count
            elif type_ == "synonym":
                eligible_count = syn_count
            else:  # "both"
                eligible_count = sum(1 for w in group_words if _is_eligible(w, "both"))
            if eligible_count > 0:
                options.append(
                    GameGroupOption(
                        group_number=gnum,
                        definition_count=def_count,
                        synonym_count=syn_count,
                        eligible_count=eligible_count,
                    )
                )
        return GameOptions(groups=options)

    # ------------------------------------------------------------------
    # build_quiz
    # ------------------------------------------------------------------

    def build_quiz(
        self,
        *,
        type_: str,
        groups: list[int] | None,
        count: int,
        seed: int,
    ) -> QuizRound:
        """Build a deterministic quiz round.

        Parameters
        ----------
        type_:
            ``"definition"``, ``"synonym"``, or ``"both"``.
        groups:
            Restrict the pool to these group numbers; ``None``/empty = all.
        count:
            Maximum number of questions to generate.
        seed:
            RNG seed for determinism.
        """
        rng = _random_module.Random(seed)

        pool = _load_pool(self._session, groups=groups or None)
        eligible = [w for w in pool if _is_eligible(w, type_)]

        needed = 4
        if len(eligible) < needed:
            return QuizRound(
                questions=[],
                not_enough=True,
                needed=needed,
                available=len(eligible),
            )

        # Shuffle the pool to randomize question selection
        shuffled = list(eligible)
        rng.shuffle(shuffled)
        selected = shuffled[:count]

        questions: list[QuizQuestion] = []
        for wi in selected:
            kind = _pick_kind(wi, type_, rng)
            # Guard: if the chosen kind has no content, skip this word
            if kind == "definition" and not wi.definitions:
                continue
            if kind == "synonym" and not wi.synonyms:
                continue

            correct_answer = _pick_answer(wi, kind, rng)

            # Build distractor pool: same-kind answers from OTHER eligible words
            distractor_candidates: list[str] = []
            for other in eligible:
                if other.word_id == wi.word_id:
                    continue
                if kind == "definition":
                    distractor_candidates.extend(other.definitions)
                else:
                    distractor_candidates.extend(other.synonyms)

            # Remove duplicates and the correct answer
            seen: set[str] = {correct_answer}
            unique_distractors: list[str] = []
            for cand in distractor_candidates:
                if cand not in seen:
                    seen.add(cand)
                    unique_distractors.append(cand)

            if len(unique_distractors) < 3:
                # Not enough distractors for this question — skip it
                continue

            distractors = rng.sample(unique_distractors, 3)
            options = [*distractors, correct_answer]
            rng.shuffle(options)
            answer_index = options.index(correct_answer)

            # prompt is the word itself; answer is the definition/synonym
            questions.append(
                QuizQuestion(
                    word=wi.word,
                    slug=wi.slug,
                    kind=kind,
                    prompt=wi.word,
                    options=options,
                    answer_index=answer_index,
                    group_number=wi.group_number,
                )
            )

        return QuizRound(
            questions=questions,
            not_enough=False,
            needed=needed,
            available=len(eligible),
        )

    # ------------------------------------------------------------------
    # build_matching
    # ------------------------------------------------------------------

    def build_matching(
        self,
        *,
        type_: str,
        groups: list[int] | None,
        size: int,
        seed: int,
    ) -> MatchingRound:
        """Build a deterministic matching round.

        Parameters
        ----------
        type_:
            ``"definition"``, ``"synonym"``, or ``"both"``.
        groups:
            Restrict the pool to these group numbers; ``None``/empty = all.
        size:
            Number of pairs to include (clamped to [2, available]).
        seed:
            RNG seed for determinism.
        """
        rng = _random_module.Random(seed)

        pool = _load_pool(self._session, groups=groups or None)
        eligible = [w for w in pool if _is_eligible(w, type_)]

        needed = 2
        if len(eligible) < needed:
            return MatchingRound(
                pairs=[],
                not_enough=True,
                needed=needed,
                available=len(eligible),
            )

        actual_size = max(needed, min(size, len(eligible)))
        shuffled = list(eligible)
        rng.shuffle(shuffled)
        selected = shuffled[:actual_size]

        pairs: list[MatchingPair] = []
        for wi in selected:
            kind = _pick_kind(wi, type_, rng)
            # Guard fallback: if the chosen kind unavailable, use the other
            if kind == "definition" and not wi.definitions:
                kind = "synonym"
            elif kind == "synonym" and not wi.synonyms:
                kind = "definition"

            match_text = _pick_answer(wi, kind, rng)
            pairs.append(
                MatchingPair(
                    word=wi.word,
                    slug=wi.slug,
                    kind=kind,
                    match_text=match_text,
                    group_number=wi.group_number,
                )
            )

        return MatchingRound(pairs=pairs, not_enough=False, needed=needed, available=len(eligible))
