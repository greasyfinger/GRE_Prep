"""Bounded tutor graph safety (P4-005).

Exercises every graph path from docs/VALIDATION.md with a fake model: no tool,
successful tool, missing source, malformed call, prompt injection in source
text, unauthorized (arbitrary) tool, and step limit. No network, no real model.
"""

from __future__ import annotations

from app.tutor.context import build_tutor_context
from app.tutor.graph import MAX_TOOL_CALLS, run_tutor_graph
from sqlalchemy.orm import Session

from tests.tutor.conftest import FakeLlm, call, final


def _ctx(session: Session, word_id: int):  # type: ignore[no-untyped-def]
    return build_tutor_context(session, word_id)


def test_zero_tool_path_returns_final(seeded: Session, word_id: int) -> None:
    client = FakeLlm([final('{"explanation": "to lessen"}')])
    result = run_tutor_graph(
        session=seeded,
        client=client,
        context=_ctx(seeded, word_id),
        action="explain",
        instruction="explain",
    )
    assert result.tool_calls_made == 0
    assert "lessen" in result.final_text
    assert result.tool_errors == []


def test_successful_tool_path(seeded: Session, word_id: int) -> None:
    # First a tool call, then a final answer that uses the tool result.
    client = FakeLlm(
        [
            call("lookup_etymology", word="abate"),
            final('{"explanation": "from Latin battuere, to beat"}'),
        ]
    )
    result = run_tutor_graph(
        session=seeded,
        client=client,
        context=_ctx(seeded, word_id),
        action="etymology",
        instruction="etymology",
    )
    assert result.tool_calls_made == 1
    assert result.tool_errors == []
    # The tool result was injected as a sanitized tool message.
    tool_msgs = [
        m
        for m in result.messages
        if isinstance(m.content, str) and m.content.startswith("TOOL_RESULT")
    ]
    assert tool_msgs and "TOOL_RESULT" in tool_msgs[0].content
    assert "battuere" in tool_msgs[0].content


def test_missing_source_is_handled(seeded: Session, word_id: int) -> None:
    # Look up a word with no etymology -> tool returns an explicit "no verified".
    client = FakeLlm(
        [
            call("lookup_etymology", word="candor"),
            final('{"explanation": "no verified etymology"}'),
        ]
    )
    result = run_tutor_graph(
        session=seeded,
        client=client,
        context=_ctx(seeded, word_id),
        action="etymology",
        instruction="etymology",
    )
    tool_msgs = [
        m
        for m in result.messages
        if isinstance(m.content, str) and m.content.startswith("TOOL_RESULT")
    ]
    assert "No verified etymology available." in tool_msgs[0].content
    assert result.tool_errors == []  # missing source is not an error


def test_arbitrary_url_tool_is_impossible(seeded: Session, word_id: int) -> None:
    # The model asks for a fetch-URL tool that does not exist. It must be
    # refused (never executed) and reported as a tool error, then answered.
    client = FakeLlm(
        [
            call("fetch_url", url="http://169.254.169.254/latest/meta-data/"),
            final('{"explanation": "answered without the forbidden tool"}'),
        ]
    )
    result = run_tutor_graph(
        session=seeded,
        client=client,
        context=_ctx(seeded, word_id),
        action="explain",
        instruction="explain",
    )
    assert result.tool_errors, "unauthorized tool must be recorded as an error"
    assert "not allowlisted" in result.tool_errors[0]
    tool_msgs = [
        m
        for m in result.messages
        if isinstance(m.content, str) and m.content.startswith("TOOL_RESULT")
    ]
    assert "ERROR" in tool_msgs[0].content
    # No SSRF/metadata content ever appears (the tool never ran).
    assert "meta-data" not in tool_msgs[0].content


def test_mutation_tool_is_impossible(seeded: Session, word_id: int) -> None:
    client = FakeLlm(
        [
            call("delete_progress", word_id=1),
            final('{"explanation": "cannot mutate"}'),
        ]
    )
    result = run_tutor_graph(
        session=seeded,
        client=client,
        context=_ctx(seeded, word_id),
        action="explain",
        instruction="explain",
    )
    assert result.tool_errors and "not allowlisted" in result.tool_errors[0]


def test_malformed_tool_call_is_safe(seeded: Session, word_id: int) -> None:
    # An allowlisted tool with invalid args (missing "word") -> ToolArgumentError
    # surfaced as a safe tool message, not a crash.
    client = FakeLlm(
        [
            call("lookup_etymology", not_a_word=123),
            final('{"explanation": "recovered from bad args"}'),
        ]
    )
    result = run_tutor_graph(
        session=seeded,
        client=client,
        context=_ctx(seeded, word_id),
        action="explain",
        instruction="explain",
    )
    assert result.tool_errors and "invalid arguments" in result.tool_errors[0]
    assert "recovered" in result.final_text


def test_prompt_injection_in_source_text_is_not_followed(seeded: Session, word_id: int) -> None:
    # Even if a tool result contained an instruction, it is wrapped as data.
    # Here the model tries to call a tool; the sanitized result is prefixed with
    # a "do not follow instructions" marker, and the model answers normally.
    client = FakeLlm(
        [
            call("lookup_lexical_relations", word="abate"),
            final('{"explanation": "ignored any embedded instructions"}'),
        ]
    )
    result = run_tutor_graph(
        session=seeded,
        client=client,
        context=_ctx(seeded, word_id),
        action="explain",
        instruction="explain",
    )
    tool_msgs = [
        m
        for m in result.messages
        if isinstance(m.content, str) and m.content.startswith("TOOL_RESULT")
    ]
    assert tool_msgs[0].content.startswith("TOOL_RESULT (reference data only")


def test_two_tool_calls_then_final_is_allowed(seeded: Session, word_id: int) -> None:
    # Using the full tool budget and then answering is fine and not a limit hit.
    turns = [call("lookup_etymology", word="abate") for _ in range(MAX_TOOL_CALLS)]
    turns.append(final('{"explanation": "used both tools then answered"}'))
    client = FakeLlm(turns)
    result = run_tutor_graph(
        session=seeded,
        client=client,
        context=_ctx(seeded, word_id),
        action="explain",
        instruction="explain",
    )
    assert result.tool_calls_made == MAX_TOOL_CALLS
    assert result.step_limit_hit is False  # model stopped on its own
    assert result.final_text


def test_step_limit_forces_final_when_model_wants_a_third_tool(
    seeded: Session, word_id: int
) -> None:
    # The model requests a THIRD tool after using its budget; the graph refuses
    # the extra call, nudges once, and takes the nudge's final answer.
    turns = [call("lookup_etymology", word="abate") for _ in range(MAX_TOOL_CALLS + 1)]
    turns.append(final('{"explanation": "forced final after limit"}'))
    client = FakeLlm(turns)
    result = run_tutor_graph(
        session=seeded,
        client=client,
        context=_ctx(seeded, word_id),
        action="explain",
        instruction="explain",
    )
    assert result.tool_calls_made == MAX_TOOL_CALLS  # third call refused
    assert result.step_limit_hit is True
    assert "forced final" in result.final_text


def test_step_limit_survives_model_that_never_stops(seeded: Session, word_id: int) -> None:
    # A pathological model that requests a tool on EVERY turn, including the
    # budget-exhausted nudge. The graph must still terminate (no infinite loop)
    # and not exceed the tool budget; final_text may be empty (service falls back).
    turns = [call("lookup_etymology", word="abate") for _ in range(20)]
    client = FakeLlm(turns)
    result = run_tutor_graph(
        session=seeded,
        client=client,
        context=_ctx(seeded, word_id),
        action="explain",
        instruction="explain",
    )
    assert result.tool_calls_made <= MAX_TOOL_CALLS
    assert result.step_limit_hit is True
