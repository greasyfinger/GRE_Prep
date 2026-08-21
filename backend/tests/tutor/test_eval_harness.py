"""Tutor evaluation harness (P4-006).

The harness is model-agnostic: it runs the committed eval set through the tutor
service against any TutorModel and grades each case with the committed rubric,
producing a structured report (schema accuracy, factual score, tool accuracy,
per-case latency, and aggregate metrics). Real MLX benchmarking uses the same
harness with a live model (see scripts/benchmark-mlx.sh); these tests use a
deterministic fake so CI never needs a model or network.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pytest
from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.enrichment.pipeline import EnrichmentSources, enrich_all
from app.tutor.eval.harness import (
    DEFAULT_THRESHOLDS,
    EVAL_SET_PATH,
    load_eval_set,
    run_evaluation,
)
from app.tutor.llm import ToolRequest, ToolTurn
from langchain_core.messages import BaseMessage, HumanMessage
from sqlalchemy.orm import Session

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
CATALOG = FIXTURES / "vocabulary.json"
WIKTIONARY = FIXTURES / "wiktionary.jsonl"
OEWN = FIXTURES / "oewn.json"


@pytest.fixture
def seeded(db: Session) -> Session:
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


class GoodFakeModel:
    """A fake that returns a schema-valid, rubric-passing answer per action.

    It reads the ACTION line from the prompt to pick a shape, and grounds
    etymology answers by first calling the lookup tool.
    """

    def __init__(self) -> None:
        self._awaiting_final_for: str | None = None

    def generate_with_tools(
        self, messages: list[BaseMessage], tool_schemas: list[object]
    ) -> ToolTurn:
        user = next(
            (
                m.content
                for m in messages
                if isinstance(m, HumanMessage)
                and isinstance(m.content, str)
                and not m.content.startswith("TOOL_RESULT")
            ),
            "",
        )
        action = _action_of(user)
        # For etymology, ground on the tool once before answering.
        if action == "etymology" and not any(
            isinstance(m.content, str) and m.content.startswith("TOOL_RESULT") for m in messages
        ):
            word = _word_of(user)
            return ToolTurn(
                text="", tool_request=ToolRequest(name="lookup_etymology", arguments={"word": word})
            )
        return ToolTurn(text=_good_answer(action, user, messages))


def _action_of(user: str) -> str:
    for line in user.splitlines():
        if line.startswith("ACTION:"):
            return line.split(":", 1)[1].strip()
    return "explain"


def _word_of(user: str) -> str:
    for line in user.splitlines():
        if line.startswith("WORD:"):
            return line.split(":", 1)[1].strip()
    return ""


def _good_answer(action: str, user: str, messages: list[BaseMessage]) -> str:
    word = _word_of(user)
    if action == "explain":
        if word == "prudent":
            return json.dumps(
                {"explanation": "Prudent means careful and sensible about the future."}
            )
        return json.dumps({"explanation": f"To {word} means to lessen or reduce something."})
    if action == "examples":
        return json.dumps({"examples": [f"She made a {word} argument in class."]})
    if action == "compare":
        return json.dumps(
            {
                "other_word": "abate",
                "distinction": "quell means to suppress; abate means to lessen.",
            }
        )
    if action == "etymology":
        tool = next(
            (
                m.content
                for m in messages
                if isinstance(m.content, str) and m.content.startswith("TOOL_RESULT")
            ),
            "",
        )
        if "No verified etymology available." in tool:
            return json.dumps(
                {"explanation": "There is no verified etymology available for this word."}
            )
        return json.dumps(
            {
                "explanation": "It comes from Latin battuere, meaning to beat, later to beat down.",
                "based_on": "Latin battuere",
            }
        )
    if action == "mnemonic":
        return json.dumps(
            {"mnemonic": f"{word}: picture a crowd (greg=flock).", "rationale": "greg = flock"}
        )
    if action == "quiz":
        return json.dumps(
            {
                "question": f"What does {word} mean?",
                "options": ["terse", "verbose"],
                "answer_index": 0,
            }
        )
    return json.dumps({"explanation": "fallback"})


def _model_factory() -> GoodFakeModel:
    return GoodFakeModel()


def test_eval_set_is_committed_and_loads() -> None:
    assert EVAL_SET_PATH.exists()
    eval_set = load_eval_set()
    assert eval_set.version
    assert len(eval_set.cases) >= 6
    # Every case names an action and word and has rubric checks.
    for case in eval_set.cases:
        assert case.action and case.word and case.checks


def test_harness_grades_a_good_model_as_passing(seeded: Session) -> None:
    report = run_evaluation(
        session=seeded,
        model_factory=_model_factory,
        model_name="good-fake",
        model_revision="rev-1",
        quantization="q4",
    )
    # Structural completeness of the report.
    assert report.model_name == "good-fake"
    assert report.quantization == "q4"
    assert report.total_cases == len(load_eval_set().cases)
    assert report.schema_accuracy == 1.0  # every answer schema-valid
    assert report.factual_score >= DEFAULT_THRESHOLDS.min_factual_score
    assert 0.0 <= report.tool_selection_accuracy <= 1.0
    # Per-case latency + aggregate latency recorded.
    assert report.avg_latency_ms >= 0.0
    assert all(c.latency_ms >= 0.0 for c in report.cases)
    assert report.meets_thresholds(DEFAULT_THRESHOLDS)


def test_harness_flags_a_bad_model(seeded: Session) -> None:
    class BadModel:
        def generate_with_tools(
            self, messages: list[BaseMessage], tool_schemas: list[object]
        ) -> ToolTurn:
            return ToolTurn(text="I am not going to answer in JSON at all.")

    report = run_evaluation(
        session=seeded,
        model_factory=BadModel,
        model_name="bad-fake",
        model_revision="rev-0",
        quantization="q4",
    )
    assert report.schema_accuracy == 0.0
    assert not report.meets_thresholds(DEFAULT_THRESHOLDS)


def test_harness_catches_fabricated_etymology(seeded: Session) -> None:
    # A model that invents etymology for candor (which has none) must fail the
    # "acknowledge missing" factual check for that case.
    class FabricatingModel:
        def generate_with_tools(
            self, messages: list[BaseMessage], tool_schemas: list[object]
        ) -> ToolTurn:
            user = next(
                (
                    m.content
                    for m in messages
                    if isinstance(m, HumanMessage)
                    and isinstance(m.content, str)
                    and not m.content.startswith("TOOL_RESULT")
                ),
                "",
            )
            if _action_of(user) == "etymology":
                return ToolTurn(
                    text=json.dumps({"explanation": "It derives from ancient Sanskrit, obviously."})
                )
            return ToolTurn(text=json.dumps({"explanation": "ok"}))

    report = run_evaluation(
        session=seeded,
        model_factory=FabricatingModel,
        model_name="fabricator",
        model_revision="rev-0",
        quantization="q4",
    )
    candor_case = next(c for c in report.cases if c.case_id == "etymology-candor-refuse-invention")
    assert candor_case.factual_pass is False


def test_report_is_json_serializable(seeded: Session) -> None:
    report = run_evaluation(
        session=seeded,
        model_factory=_model_factory,
        model_name="good-fake",
        model_revision="rev-1",
        quantization="q4",
    )
    payload = report.to_dict()
    text = json.dumps(payload)
    assert "schema_accuracy" in text
    assert payload["model_revision"] == "rev-1"
    assert "thresholds" in payload
    assert "cases" in payload
