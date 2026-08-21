"""Tutor service: validation/repair, timeout, cache, fallback (P4-005)."""

from __future__ import annotations

import datetime as dt
import time

from app.catalog.models import CatalogImport, Definition, Source, Word
from app.tutor.llm import ToolTurn
from app.tutor.schemas import TutorAction
from app.tutor.service import TutorService
from sqlalchemy.orm import Session

from tests.tutor.conftest import FakeLlm, final


def _service(session: Session, model: object, **kw: object) -> TutorService:
    return TutorService(
        session,
        client=model,  # type: ignore[arg-type]
        model_name="fake",
        model_revision="rev-1",
        quantization="q4",
        cache={},  # isolated per test
        **kw,  # type: ignore[arg-type]
    )


def test_valid_response_is_validated_and_labeled(seeded: Session, word_id: int) -> None:
    model = FakeLlm([final('{"explanation": "to become less intense"}')])
    result = _service(seeded, model).generate(word_id=word_id, action=TutorAction.explain)
    assert result.available is True
    assert result.response is not None
    assert result.response["content_type"] == "generated"
    # Server stamps authoritative meta with explicit versions + source hashes.
    assert result.response["meta"]["model"] == "fake"
    assert result.response["meta"]["prompt_version"]
    assert result.response["meta"]["source_hashes"]


def test_model_cannot_forge_content_type(seeded: Session, word_id: int) -> None:
    # Even if the model claims content_type "curated", the schema forces
    # "generated".
    model = FakeLlm([final('{"explanation": "x", "content_type": "curated"}')])
    result = _service(seeded, model).generate(word_id=word_id, action=TutorAction.explain)
    assert result.available is True
    assert result.response is not None
    assert result.response["content_type"] == "generated"


def test_malformed_output_is_repaired(seeded: Session, word_id: int) -> None:
    # First output is prose (not JSON); the repair turn returns valid JSON.
    model = FakeLlm(
        [
            final("Sure! Here's an explanation: abate means to lessen."),
            final('{"explanation": "abate means to lessen"}'),
        ]
    )
    result = _service(seeded, model).generate(word_id=word_id, action=TutorAction.explain)
    assert result.available is True
    assert result.response is not None
    assert "lessen" in result.response["explanation"]


def test_unrepairable_output_falls_back(seeded: Session, word_id: int) -> None:
    # Both the answer and the repair are non-JSON prose -> safe fallback.
    model = FakeLlm([final("not json"), final("still not json")])
    result = _service(seeded, model).generate(word_id=word_id, action=TutorAction.explain)
    assert result.available is False
    assert result.response is None
    assert result.error


def test_no_model_configured_is_graceful(seeded: Session, word_id: int) -> None:
    # Tutor down/not configured: never raises; returns an unavailable result so
    # the core study flow keeps working.
    result = TutorService(seeded, client=None).generate(word_id=word_id, action=TutorAction.explain)
    assert result.available is False
    assert result.error


def test_model_exception_is_caught(seeded: Session, word_id: int) -> None:
    class BoomModel:
        def generate_with_tools(
            self, messages: list[object], tool_schemas: list[object]
        ) -> ToolTurn:
            raise RuntimeError("model crashed")

    result = _service(seeded, BoomModel()).generate(word_id=word_id, action=TutorAction.explain)
    assert result.available is False
    assert "unavailable" in (result.error or "").lower()


def test_timeout_is_enforced(seeded: Session, word_id: int) -> None:
    class SlowModel:
        def generate_with_tools(
            self, messages: list[object], tool_schemas: list[object]
        ) -> ToolTurn:
            time.sleep(2.0)
            return final('{"explanation": "too late"}')

    result = _service(seeded, SlowModel(), timeout_seconds=0.2).generate(
        word_id=word_id, action=TutorAction.explain
    )
    assert result.available is False
    assert "timed out" in (result.error or "").lower()


def test_identical_request_is_cached(seeded: Session, word_id: int) -> None:
    model = FakeLlm(
        [
            final('{"explanation": "first"}'),
            final('{"explanation": "second"}'),
        ]
    )
    svc = _service(seeded, model)
    first = svc.generate(word_id=word_id, action=TutorAction.explain)
    second = svc.generate(word_id=word_id, action=TutorAction.explain)
    assert first.cached is False
    assert second.cached is True
    # The cached hit returns the first artifact and did not consult the model
    # again (only one generate call happened).
    assert second.response == first.response
    assert len(model.calls) == 1


def test_cache_key_distinguishes_words_with_identical_sources(seeded: Session) -> None:
    # Regression: two DIFFERENT words that happen to share identical enrichment
    # content hashes must not collide in the tutor cache. Before the fix the key
    # was built from source hashes only, so word B would be served word A's
    # generated artifact.
    src = Source(name="collide-src", kind="catalog", license="x", license_url="u")
    seeded.add(src)
    seeded.flush()
    imp = CatalogImport(
        source_id=src.id,
        source_version="v",
        content_hash="collide-import",
        normalizer_version="n",
        retrieved_at=dt.datetime(2026, 1, 1, tzinfo=dt.UTC),
    )
    seeded.add(imp)
    seeded.flush()
    ids: dict[str, int] = {}
    for slug, surface in [("collide-a", "collidea"), ("collide-b", "collideb")]:
        w = Word(
            source_id=src.id,
            import_id=imp.id,
            slug=slug,
            word=surface,
            normalized=surface,
            group_number=1,
        )
        seeded.add(w)
        seeded.flush()
        # Identical definition content hash on both words (the collision trigger).
        seeded.add(
            Definition(
                word_id=w.id,
                position=0,
                part_of_speech="noun",
                definition="identical text",
                synonyms=None,
                source_name="s",
                source_version="v",
                canonical_url="c",
                license="l",
                license_url="u",
                retrieved_at=dt.datetime(2026, 1, 1, tzinfo=dt.UTC),
                source_revision=None,
                content_hash="SHARED_DEF_HASH",
                normalizer_version="n",
            )
        )
        ids[slug] = w.id
    seeded.commit()

    model = FakeLlm(
        [final('{"explanation": "answer for A"}'), final('{"explanation": "answer for B"}')]
    )
    svc = _service(seeded, model)
    a = svc.generate(word_id=ids["collide-a"], action=TutorAction.explain)
    b = svc.generate(word_id=ids["collide-b"], action=TutorAction.explain)

    assert a.available and b.available
    assert b.cached is False, "word B must not be served word A's cached artifact"
    assert a.response is not None and b.response is not None
    assert a.response["explanation"] == "answer for A"
    assert b.response["explanation"] == "answer for B"
    assert len(model.calls) == 2  # both words consulted the model


def test_timeout_returns_within_wall_clock(seeded: Session, word_id: int) -> None:
    # Regression: a hung model must not block generate() past the timeout. The
    # ThreadPoolExecutor context manager's shutdown(wait=True) previously made
    # generate() block for the model's full duration despite the timeout firing.
    class HangingModel:
        def generate_with_tools(
            self, messages: list[object], tool_schemas: list[object]
        ) -> ToolTurn:
            time.sleep(3.0)
            return final('{"explanation": "too late"}')

    started = time.perf_counter()
    result = _service(seeded, HangingModel(), timeout_seconds=0.2).generate(
        word_id=word_id, action=TutorAction.explain
    )
    elapsed = time.perf_counter() - started

    assert result.available is False
    assert "timed out" in (result.error or "").lower()
    # generate() must return shortly after the timeout, NOT after ~3s.
    assert elapsed < 1.5, f"generate() blocked for {elapsed:.2f}s past the 0.2s timeout"


def test_quiz_action_produces_valid_quiz(seeded: Session, word_id: int) -> None:
    model = FakeLlm(
        [final('{"question": "abate means?", "options": ["lessen", "grow"], "answer_index": 0}')]
    )
    result = _service(seeded, model).generate(word_id=word_id, action=TutorAction.quiz)
    assert result.available is True
    assert result.response is not None
    assert result.response["options"][result.response["answer_index"]] == "lessen"
