"""Reactive tutor service (M4-002b).

The reactive tutor runs AFTER the judge grades a learner's understanding. Where
the judge says *what* was wrong, the reactive tutor explains *how to fix it*: it
takes the word, the curated definition, and the judge's correction + missed
points, and returns ONE structured remediation targeted at that specific gap
(what was wrong, why, one example, one memory hook).

It is built on the shared LangChain seam (:mod:`app.tutor.llm`) using
``client.structured`` — single-shot, no bespoke JSON scraping. Like the judge it
is read-only and degrades gracefully: if the model is unavailable the judge
grade + correction still stand and remediation is simply omitted (the study flow
is never blocked).

The six legacy tutor actions (explain/etymology/examples/…) remain available as
optional on-demand calls via :class:`app.tutor.service.TutorService`; this
reactive remediation is the default in the learn/review loop, not those.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from dataclasses import dataclass

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from sqlalchemy.orm import Session

from app.tutor.context import TutorContext, build_tutor_context
from app.tutor.judge_schemas import (
    RemediationDraft,
    RemediationResponse,
    ungraded_meta,
)
from app.tutor.llm import LlmClient

REMEDIATION_SYSTEM_PROMPT = (
    "You are a supportive vocabulary tutor helping a learner right after they "
    "attempted to define one English word. You are given the word, its curated "
    "definition, and the examiner's correction of the learner's misunderstanding. "
    "Explain, briefly and encouragingly, what the learner got wrong (empty if they "
    "were correct), WHY the correct meaning is what it is (grounded ONLY in the "
    "curated definition — do NOT invent etymology, history, or citations), ONE short "
    "original example sentence using the word correctly, and ONE vivid memory hook. "
    "Return ONLY the structured remediation."
)


@dataclass
class RemediationResult:
    """Outcome of a reactive-tutor call.

    ``available`` is False on any fallback (model down/timeout/unparseable): the
    caller shows the judge grade + correction without remediation and moves on.
    """

    available: bool
    response: RemediationResponse | None = None
    error: str | None = None


class RemediationService:
    """Produces one reactive remediation for a graded attempt, safely."""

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

    def remediate(
        self, *, word_id: int, correction: str, missed_points: list[str]
    ) -> RemediationResult:
        """Explain the specific gap the judge found, or fall back gracefully."""
        if self._client is None:
            return RemediationResult(available=False, error="Tutor model not configured.")

        try:
            context = build_tutor_context(self._session, word_id)
        except LookupError:
            return RemediationResult(available=False, error="Word not found.")

        try:
            response = self._run_with_timeout(context, correction, missed_points)
        except FuturesTimeout:
            return RemediationResult(available=False, error="Tutor timed out.")
        except Exception as exc:  # any model failure -> safe fallback
            return RemediationResult(available=False, error=f"Tutor unavailable: {exc}")

        if response is None:
            return RemediationResult(
                available=False, error="Tutor could not produce a valid remediation."
            )
        return RemediationResult(available=True, response=response)

    def _run_with_timeout(
        self, context: TutorContext, correction: str, missed_points: list[str]
    ) -> RemediationResponse | None:
        pool = ThreadPoolExecutor(max_workers=1)
        future = pool.submit(self._remediate_once, context, correction, missed_points)
        try:
            result = future.result(timeout=self._timeout)
        except FuturesTimeout:
            pool.shutdown(wait=False)
            raise
        pool.shutdown(wait=True)
        return result

    def _remediate_once(
        self, context: TutorContext, correction: str, missed_points: list[str]
    ) -> RemediationResponse | None:
        assert self._client is not None
        messages = self._build_messages(context, correction, missed_points)
        draft = self._client.structured(messages, RemediationDraft)
        if draft is None:
            return None
        meta = ungraded_meta(
            model=self._model_name,
            model_revision=self._model_revision,
            quantization=self._quantization,
        )
        return RemediationResponse.from_draft(draft, meta)

    def _build_messages(
        self, context: TutorContext, correction: str, missed_points: list[str]
    ) -> list[BaseMessage]:
        definition_lines = [
            f"DEFINITION {i} [{d.part_of_speech}] (curated): {d.definition}"
            for i, d in enumerate(context.definitions, start=1)
        ] or ["DEFINITION: (none provided)"]
        missed = "; ".join(missed_points) if missed_points else "(none)"
        user = (
            f"WORD: {context.word}\n"
            + "\n".join(definition_lines)
            + f"\n\nEXAMINER CORRECTION: {correction or '(the learner was correct)'}"
            + f"\nMISSED POINTS: {missed}"
        )
        return [SystemMessage(content=REMEDIATION_SYSTEM_PROMPT), HumanMessage(content=user)]
