"""Real-model judge smoke check (M4-002).

Grades two hand-written understandings of one seeded word against a *real* local
MLX server (via the shared LlmClient seam) and asserts the judge behaves
sanely: a correct understanding must grade at least as well as a wrong one, and
the wrong one must not grade ``easy``. This proves end-to-end that the judge
runs on the real model — it never fabricates a verdict.

If no model server is reachable it exits non-zero with an explicit message
(the caller records the blocker); it does NOT invent a passing result.

Usage (invoked by scripts/judge-smoke.sh):

    python -m app.tutor.eval.judge_smoke \\
        --base-url http://127.0.0.1:8080/v1 \\
        --model mlx-community/Qwen2.5-7B-Instruct-4bit
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
import urllib.error
import urllib.request
from pathlib import Path

from sqlalchemy import select

from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.catalog.models import Word
from app.db.base import Base
from app.db.session import get_engine, get_session_factory
from app.tutor.judge_schemas import JudgeGrade, grade_to_rating
from app.tutor.judge_service import JudgeService
from app.tutor.llm import ChatModelClient

_ORDER = {JudgeGrade.again: 0, JudgeGrade.hard: 1, JudgeGrade.good: 2, JudgeGrade.easy: 3}


def _probe(base_url: str, timeout: float = 5.0) -> str | None:
    url = base_url.rstrip("/") + "/models"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            if resp.status != 200:
                return f"model server at {url} returned HTTP {resp.status}"
    except Exception as exc:  # report any reachability failure, never fabricate
        return f"cannot reach model server at {url}: {exc}"
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Smoke-test the judge on a real MLX model.")
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--fixtures", type=Path, default=Path("../fixtures"))
    parser.add_argument("--timeout", type=float, default=60.0)
    args = parser.parse_args(argv)

    probe_error = _probe(args.base_url)
    if probe_error is not None:
        print(f"JUDGE SMOKE BLOCKED: {probe_error}", file=sys.stderr)
        print(
            "Start a local MLX server first, e.g.:\n"
            f"  python -m mlx_lm.server --model {args.model} --port 8080\n"
            "then re-run. This check never fabricates a verdict.",
            file=sys.stderr,
        )
        return 3

    engine = get_engine()
    Base.metadata.create_all(engine)
    factory = get_session_factory()
    session = factory()
    try:
        import_from_adapter(session, FileCatalogAdapter(args.fixtures / "vocabulary.json"))
        session.commit()
        word = session.scalars(select(Word).where(Word.slug == "abate")).one()

        service = JudgeService(
            session,
            client=ChatModelClient(base_url=args.base_url, model_name=args.model),
            model_name=args.model,
            model_revision="served",
            quantization="4bit",
            timeout_seconds=args.timeout,
        )
        correct = service.grade(word_id=word.id, understanding="to lessen or die down in intensity")
        wrong = service.grade(word_id=word.id, understanding="to grow larger and more intense")
    finally:
        session.close()

    if not correct.graded or correct.verdict is None:
        print(f"JUDGE SMOKE FAILED: correct understanding was ungraded ({correct.error})")
        return 1
    if not wrong.graded or wrong.verdict is None:
        print(f"JUDGE SMOKE FAILED: wrong understanding was ungraded ({wrong.error})")
        return 1

    c_grade, w_grade = correct.verdict.grade, wrong.verdict.grade
    print(f"correct='to lessen' -> {c_grade.value} (rating {int(grade_to_rating(c_grade))})")
    print(f"wrong='to grow'     -> {w_grade.value} (rating {int(grade_to_rating(w_grade))})")
    print(
        f"correction(wrong): {wrong.verdict.correction!r} at {dt.datetime.now(dt.UTC).isoformat()}"
    )

    ok = _ORDER[c_grade] >= _ORDER[w_grade] and w_grade is not JudgeGrade.easy
    if not ok:
        print("JUDGE SMOKE FAILED: judge did not rank a correct answer over a wrong one.")
        return 1
    print("JUDGE SMOKE PASS: real model graded understanding sanely.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
