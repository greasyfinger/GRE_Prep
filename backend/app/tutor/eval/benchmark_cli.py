"""Real-model benchmark runner (P4-006).

Runs the committed evaluation set against a *real* local MLX model exposed via
an OpenAI-compatible server (e.g. ``mlx_lm.server``) and writes a JSON report
with exact model revision, quantization, latency, throughput, memory, and
schema/tool/factual accuracy.

This runner deliberately does NOT fabricate results. If it cannot reach a real
model server it exits non-zero with an explicit, actionable message so the
blocker is recorded rather than papered over. CI never invokes this; it uses
the harness with a fake model instead.

Usage (invoked by scripts/benchmark-mlx.sh):

    python -m app.tutor.eval.benchmark_cli \
        --base-url http://127.0.0.1:8080/v1 \
        --model mlx-community/Qwen2.5-7B-Instruct-4bit \
        --revision <hf-sha> --quantization 4bit \
        --out artifacts/P4-006/benchmarks/report.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.db.base import Base
from app.db.session import get_engine, get_session_factory
from app.enrichment.pipeline import EnrichmentSources, enrich_all
from app.tutor.eval.harness import DEFAULT_THRESHOLDS, run_evaluation
from app.tutor.model import OpenAICompatibleModel


def _probe_server(base_url: str, timeout: float = 5.0) -> str | None:
    """Return an error string if the model server is unreachable, else None."""
    url = base_url.rstrip("/") + "/models"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            if resp.status != 200:
                return f"model server at {url} returned HTTP {resp.status}"
    except urllib.error.URLError as exc:
        return f"cannot reach model server at {url}: {exc.reason}"
    except Exception as exc:
        return f"cannot reach model server at {url}: {exc}"
    return None


def _seed(session_factory, fixtures: Path) -> None:  # type: ignore[no-untyped-def]
    session = session_factory()
    try:
        import_from_adapter(session, FileCatalogAdapter(fixtures / "vocabulary.json"))
        session.commit()
        sources = EnrichmentSources.from_files(
            wiktionary_path=fixtures / "wiktionary.jsonl",
            oewn_path=fixtures / "oewn.json",
            source_version="benchmark-fixture",
            retrieved_at=dt.datetime.now(dt.UTC),
        )
        enrich_all(session, sources)
        session.commit()
    finally:
        session.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark a real MLX tutor model.")
    parser.add_argument("--base-url", required=True, help="OpenAI-compatible base URL.")
    parser.add_argument("--model", required=True, help="Model name/path served.")
    parser.add_argument("--revision", default="unknown", help="Exact model revision (HF sha).")
    parser.add_argument("--quantization", default="4bit")
    parser.add_argument("--out", type=Path, required=True, help="Report JSON output path.")
    parser.add_argument("--fixtures", type=Path, default=Path("../fixtures"))
    parser.add_argument("--timeout", type=float, default=60.0)
    args = parser.parse_args(argv)

    # Hard requirement: a real model server must be reachable. No fake fallback.
    probe_error = _probe_server(args.base_url)
    if probe_error is not None:
        print(f"BENCHMARK BLOCKED: {probe_error}", file=sys.stderr)
        print(
            "Start a local MLX OpenAI-compatible server first, e.g.:\n"
            "  pip install mlx-lm && python -m mlx_lm.server "
            "--model mlx-community/Qwen2.5-7B-Instruct-4bit --port 8080\n"
            "then re-run. This runner never fabricates benchmark output.",
            file=sys.stderr,
        )
        return 3

    engine = get_engine()
    Base.metadata.create_all(engine)
    factory = get_session_factory()
    _seed(factory, args.fixtures)

    session = factory()
    try:

        def _model() -> OpenAICompatibleModel:
            return OpenAICompatibleModel(base_url=args.base_url, model_name=args.model)

        started = time.perf_counter()
        report = run_evaluation(
            session=session,
            model_factory=_model,
            model_name=args.model,
            model_revision=args.revision,
            quantization=args.quantization,
            timeout_seconds=args.timeout,
        )
        wall = time.perf_counter() - started
    finally:
        session.close()

    payload = report.to_dict(DEFAULT_THRESHOLDS)
    payload["wall_seconds"] = round(wall, 2)
    payload["throughput_cases_per_min"] = (
        round(report.total_cases / wall * 60, 2) if wall > 0 else 0.0
    )
    payload["generated_at"] = dt.datetime.now(dt.UTC).isoformat()

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Wrote benchmark report to {args.out}")
    print(
        f"schema_accuracy={payload['schema_accuracy']} "
        f"factual_score={payload['factual_score']} "
        f"tool_selection_accuracy={payload['tool_selection_accuracy']} "
        f"avg_latency_ms={payload['avg_latency_ms']} "
        f"meets_thresholds={payload['meets_thresholds']}"
    )
    return 0 if payload["meets_thresholds"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
