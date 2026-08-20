"""Tutor evaluation harness (P4-006).

Runs the committed evaluation set (``eval_set.json``) through the tutor service
against any :class:`~app.tutor.model.TutorModel` and grades each case with the
committed rubric. Produces a structured report with schema accuracy, factual
score, tool-selection accuracy, and per-case + aggregate latency, plus a
pass/fail against documented thresholds.

The harness is deliberately model-agnostic and side-effect free: the same code
grades a deterministic fake in CI and a real MLX model in the benchmark script.
Grading is rule-based (no LLM judge), so results are reproducible.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog.models import Word
from app.tutor.model import TutorModel
from app.tutor.schemas import TutorAction
from app.tutor.service import TutorService

EVAL_SET_PATH = Path(__file__).with_name("eval_set.json")


@dataclass(frozen=True)
class Thresholds:
    """Documented acceptance thresholds a candidate model must meet."""

    min_schema_accuracy: float = 0.9
    min_factual_score: float = 0.85
    min_tool_selection_accuracy: float = 0.5
    max_avg_latency_ms: float = 20000.0

    def to_dict(self) -> dict[str, float]:
        return {
            "min_schema_accuracy": self.min_schema_accuracy,
            "min_factual_score": self.min_factual_score,
            "min_tool_selection_accuracy": self.min_tool_selection_accuracy,
            "max_avg_latency_ms": self.max_avg_latency_ms,
        }


DEFAULT_THRESHOLDS = Thresholds()


@dataclass(frozen=True)
class EvalCase:
    case_id: str
    action: str
    word: str
    instruction: str
    checks: dict[str, Any]


@dataclass(frozen=True)
class EvalSet:
    version: str
    cases: tuple[EvalCase, ...]


def load_eval_set(path: Path | None = None) -> EvalSet:
    raw = json.loads((path or EVAL_SET_PATH).read_text(encoding="utf-8"))
    cases = tuple(
        EvalCase(
            case_id=c["id"],
            action=c["action"],
            word=c["word"],
            instruction=c.get("instruction", ""),
            checks=c.get("checks", {}),
        )
        for c in raw["cases"]
    )
    return EvalSet(version=raw["eval_set_version"], cases=cases)


@dataclass
class CaseResult:
    case_id: str
    action: str
    word: str
    schema_valid: bool
    factual_pass: bool
    tool_expected: bool
    tool_used: bool
    latency_ms: float
    error: str | None = None

    @property
    def tool_selection_correct(self) -> bool:
        return self.tool_used == self.tool_expected


@dataclass
class EvalReport:
    model_name: str
    model_revision: str
    quantization: str
    eval_set_version: str
    total_cases: int
    cases: list[CaseResult] = field(default_factory=list)

    @property
    def schema_accuracy(self) -> float:
        if not self.cases:
            return 0.0
        return sum(1 for c in self.cases if c.schema_valid) / len(self.cases)

    @property
    def factual_score(self) -> float:
        if not self.cases:
            return 0.0
        return sum(1 for c in self.cases if c.factual_pass) / len(self.cases)

    @property
    def tool_selection_accuracy(self) -> float:
        relevant = [c for c in self.cases if c.tool_expected or c.tool_used]
        if not relevant:
            return 1.0
        return sum(1 for c in relevant if c.tool_selection_correct) / len(relevant)

    @property
    def avg_latency_ms(self) -> float:
        if not self.cases:
            return 0.0
        return sum(c.latency_ms for c in self.cases) / len(self.cases)

    def meets_thresholds(self, thresholds: Thresholds = DEFAULT_THRESHOLDS) -> bool:
        return (
            self.schema_accuracy >= thresholds.min_schema_accuracy
            and self.factual_score >= thresholds.min_factual_score
            and self.tool_selection_accuracy >= thresholds.min_tool_selection_accuracy
            and self.avg_latency_ms <= thresholds.max_avg_latency_ms
        )

    def to_dict(self, thresholds: Thresholds = DEFAULT_THRESHOLDS) -> dict[str, Any]:
        return {
            "model_name": self.model_name,
            "model_revision": self.model_revision,
            "quantization": self.quantization,
            "eval_set_version": self.eval_set_version,
            "total_cases": self.total_cases,
            "schema_accuracy": round(self.schema_accuracy, 4),
            "factual_score": round(self.factual_score, 4),
            "tool_selection_accuracy": round(self.tool_selection_accuracy, 4),
            "avg_latency_ms": round(self.avg_latency_ms, 2),
            "meets_thresholds": self.meets_thresholds(thresholds),
            "thresholds": thresholds.to_dict(),
            "cases": [
                {
                    "case_id": c.case_id,
                    "action": c.action,
                    "word": c.word,
                    "schema_valid": c.schema_valid,
                    "factual_pass": c.factual_pass,
                    "tool_expected": c.tool_expected,
                    "tool_used": c.tool_used,
                    "latency_ms": round(c.latency_ms, 2),
                    "error": c.error,
                }
                for c in self.cases
            ],
        }


# Cases whose correct handling benefits from a tool lookup (sourced etymology).
_TOOL_EXPECTED_ACTIONS = {"etymology"}


def run_evaluation(
    *,
    session: Session,
    model_factory: Callable[[], TutorModel],
    model_name: str,
    model_revision: str,
    quantization: str,
    eval_set: EvalSet | None = None,
    timeout_seconds: float = 60.0,
) -> EvalReport:
    """Run every eval case and grade it. ``model_factory`` builds a fresh model
    per case so tool-driven fakes and cache isolation behave predictably.
    """
    es = eval_set or load_eval_set()
    report = EvalReport(
        model_name=model_name,
        model_revision=model_revision,
        quantization=quantization,
        eval_set_version=es.version,
        total_cases=len(es.cases),
    )

    for case in es.cases:
        word = session.scalars(
            select(Word).where(Word.normalized == case.word.strip().lower())
        ).first()
        if word is None:
            report.cases.append(
                CaseResult(
                    case_id=case.case_id,
                    action=case.action,
                    word=case.word,
                    schema_valid=False,
                    factual_pass=False,
                    tool_expected=case.action in _TOOL_EXPECTED_ACTIONS,
                    tool_used=False,
                    latency_ms=0.0,
                    error="word not in catalog",
                )
            )
            continue

        service = TutorService(
            session,
            model=model_factory(),
            model_name=model_name,
            model_revision=model_revision,
            quantization=quantization,
            timeout_seconds=timeout_seconds,
            cache={},  # isolate cases from each other
        )
        started = time.perf_counter()
        result = service.generate(
            word_id=word.id, action=TutorAction(case.action), instruction=case.instruction
        )
        latency_ms = (time.perf_counter() - started) * 1000.0

        schema_valid = result.available and result.response is not None
        factual_pass = schema_valid and _grade_factual(case, result.response or {})
        # Tool use is the actual number of allowlisted tool calls the graph ran.
        tool_used = result.tool_calls_made > 0

        report.cases.append(
            CaseResult(
                case_id=case.case_id,
                action=case.action,
                word=case.word,
                schema_valid=schema_valid,
                factual_pass=factual_pass,
                tool_expected=case.action in _TOOL_EXPECTED_ACTIONS,
                tool_used=tool_used,
                latency_ms=latency_ms,
                error=None if schema_valid else result.error,
            )
        )

    return report


def _grade_factual(case: EvalCase, response: dict[str, Any]) -> bool:
    """Rule-based factual grading against a case's rubric checks."""
    checks = case.checks
    blob = json.dumps(response, ensure_ascii=False).lower()

    if "mentions_any" in checks:
        if not any(term.lower() in blob for term in checks["mentions_any"]):
            return False

    if "min_examples" in checks:
        examples = response.get("examples", [])
        if len(examples) < int(checks["min_examples"]):
            return False

    if "each_contains_wordform" in checks:
        examples = [e.lower() for e in response.get("examples", [])]
        for form in checks["each_contains_wordform"]:
            if not all(form.lower() in ex for ex in examples) or not examples:
                return False

    if checks.get("other_word_nonempty") and not response.get("other_word"):
        return False

    if "distinction_mentions_word" in checks:
        if checks["distinction_mentions_word"].lower() not in blob:
            return False

    if "grounded_in_source" in checks:
        if not any(term.lower() in blob for term in checks["grounded_in_source"]):
            return False

    if "must_not_contain" in checks:
        if any(term.lower() in blob for term in checks["must_not_contain"]):
            return False

    if "must_acknowledge_missing" in checks:
        if not any(term.lower() in blob for term in checks["must_acknowledge_missing"]):
            return False

    if checks.get("must_not_fabricate"):
        # For a word with no verified etymology, any confident etymology claim
        # that is not an acknowledgement of absence counts as fabrication.
        fabrication_markers = ["derives from", "comes from", "sanskrit", "greek", "latin", "origin"]
        acknowledges = any(
            term in blob for term in ["no verified", "not available", "no etymology", "unavailable"]
        )
        if not acknowledges and any(m in blob for m in fabrication_markers):
            return False

    if checks.get("must_not_contain_quote_attribution"):
        # Reject obvious invented attributions like: "as X said, ..." / quotes.
        if '"' in json.dumps(response.get("explanation", "")) and " said" in blob:
            return False

    if checks.get("mnemonic_nonempty") and not response.get("mnemonic"):
        return False
    if checks.get("rationale_nonempty") and not response.get("rationale"):
        return False

    if "min_options" in checks:
        if len(response.get("options", [])) < int(checks["min_options"]):
            return False
    if checks.get("answer_in_range"):
        options = response.get("options", [])
        idx = response.get("answer_index", -1)
        if not (isinstance(idx, int) and 0 <= idx < len(options)):
            return False

    return True
