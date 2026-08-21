"""Judge service: grade a learner's understanding, safely (M4-002).

The judge is the evaluator loop: single-shot, no tools, no chat. It compares the
learner's free-text understanding of one word to the *curated* definition and
returns a structured :class:`JudgeVerdict` whose ``grade`` becomes the FSRS
rating (replacing learner self-scoring).

It is built on the shared LangChain seam (:mod:`app.tutor.llm`) using
``client.structured`` — no bespoke JSON scraping. Production concerns mirror the
tutor service but are simpler because there are no tools and no repair loop:

- **Grades only against the curated definition** (rubric ``judge-rubric-1``); it
  must not invent facts. A fabricated-fact probe is covered by a test.
- **No tools, no progress writes.** The judge cannot call tools or touch
  scheduler/review/notes state; it only returns a verdict.
- **Wall-clock timeout + graceful fallback.** If the model is unavailable, slow,
  or returns unparseable output, the judge returns an *ungraded* verdict
  (``graded=False``): the caller records the attempt and leaves the schedule
  unchanged. The judge never raises into the caller.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from dataclasses import dataclass

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from sqlalchemy.orm import Session

from app.tutor.context import TutorContext, build_tutor_context
from app.tutor.judge_schemas import (
    JudgeVerdict,
    JudgeVerdictDraft,
    ungraded_meta,
)
from app.tutor.llm import LlmClient

JUDGE_SYSTEM_PROMPT = (
    "You are a strict, fair vocabulary examiner. You are given ONE English word, "
    "its curated definition(s), and a learner's free-text understanding of the "
    "word. Judge ONLY whether the learner's understanding matches the curated "
    "definition's meaning. Grade with exactly one of: again (wrong/empty/opposite), "
    "hard (partial or vague), good (core sense correct), easy (core sense plus the "
    "distinguishing nuance). Do NOT grade spelling or grammar. Do NOT reward or "
    "invent facts (etymology, trivia) that are not in the curated definition; the "
    "curated definition is the only yardstick. Give a short factual correction "
    "grounded only in the curated definition (empty if fully correct), the sense "
    "points matched and missed, and your confidence 0..1. Return ONLY the "
    "structured verdict."
)


@dataclass
class JudgeResult:
    """A judge outcome handed to the study service.

    ``graded`` is False for any fallback (model down, timeout, unparseable): the
    caller records the attempt but makes NO schedule change. When ``graded`` is
    True, ``verdict`` carries the grade that drives FSRS.
    """

    graded: bool
    verdict: JudgeVerdict | None = None
    error: str | None = None


class JudgeService:
    """Grades one understanding attempt end to end, safely."""

    def __init__(
        self,
        session: Session,
        *,
        client: LlmClient | None,
        model_name: str = "unknown",
        model_revision: str = "unknown",
        quantization: str = "unknown",
        timeout_seconds: float = 30.0,
    ) -> None:
        self._session = session
        self._client = client
        self._model_name = model_name
        self._model_revision = model_revision
        self._quantization = quantization
        self._timeout = timeout_seconds

    def grade(self, *, word_id: int, understanding: str) -> JudgeResult:
        """Grade ``understanding`` of the word, or return an ungraded fallback."""
        if self._client is None:
            return JudgeResult(graded=False, error="Judge model not configured.")

        try:
            context = build_tutor_context(self._session, word_id)
        except LookupError:
            return JudgeResult(graded=False, error="Word not found.")

        try:
            verdict = self._run_with_timeout(context, understanding)
        except FuturesTimeout:
            return JudgeResult(graded=False, error="Judge timed out; recorded ungraded.")
        except Exception as exc:  # any model failure -> safe ungraded fallback
            return JudgeResult(graded=False, error=f"Judge unavailable: {exc}")

        if verdict is None:
            return JudgeResult(graded=False, error="Judge could not produce a valid verdict.")
        return JudgeResult(graded=True, verdict=verdict)

    def _run_with_timeout(self, context: TutorContext, understanding: str) -> JudgeVerdict | None:
        # Same wall-clock discipline as TutorService: on timeout, shut the pool
        # down with wait=False so the call returns promptly and the orphaned
        # worker is abandoned rather than blocking for the model's full duration.
        pool = ThreadPoolExecutor(max_workers=1)
        future = pool.submit(self._grade_once, context, understanding)
        try:
            result = future.result(timeout=self._timeout)
        except FuturesTimeout:
            pool.shutdown(wait=False)
            raise
        pool.shutdown(wait=True)
        return result

    def _grade_once(self, context: TutorContext, understanding: str) -> JudgeVerdict | None:
        assert self._client is not None
        messages = self._build_messages(context, understanding)
        # The model produces only the judge fields (a draft); the server stamps
        # authoritative meta + content_type so a model cannot corrupt the
        # provenance of an FSRS-driving grade.
        draft = self._client.structured(messages, JudgeVerdictDraft)
        if draft is None:
            return None
        meta = ungraded_meta(
            model=self._model_name,
            model_revision=self._model_revision,
            quantization=self._quantization,
        )
        return JudgeVerdict.from_draft(draft, meta)

    def _build_messages(self, context: TutorContext, understanding: str) -> list[BaseMessage]:
        # Only curated definitions are shown as the yardstick; sourced etymology
        # and relations are deliberately omitted so the judge cannot grade on
        # facts outside the curated definition.
        definition_lines = [
            f"DEFINITION {i} [{d.part_of_speech}] (curated): {d.definition}"
            for i, d in enumerate(context.definitions, start=1)
        ] or ["DEFINITION: (none provided)"]
        user = (
            f"WORD: {context.word}\n"
            + "\n".join(definition_lines)
            + f"\n\nLEARNER UNDERSTANDING:\n{understanding.strip() or '(blank)'}"
        )
        return [SystemMessage(content=JUDGE_SYSTEM_PROMPT), HumanMessage(content=user)]
