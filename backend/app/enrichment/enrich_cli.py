"""CLI command: enrich the catalog from pinned enrichment snapshots.

Registered onto the top-level ``gre-backend`` parser (see ``app.cli``). Runs the
Wiktionary + OEWN population pipeline. The command is:

- **idempotent**: re-running makes no material change;
- **resumable**: ``--resume`` skips words already enriched, so an interrupted
  run can be continued cheaply. Words are committed in batches so an
  interruption leaves finished words persisted.

Optionally writes a JSON coverage / missing-data report to ``--report``.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

from app.db.base import Base
from app.db.session import get_engine, get_session_factory
from app.enrichment.pipeline import (
    EnrichmentSources,
    enrich_all,
    enrichment_coverage,
)


def register(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = sub.add_parser("enrich", help="Enrich catalog words from Wiktionary/OEWN snapshots.")
    parser.add_argument("--wiktionary", type=Path, default=None, help="Kaikki JSONL snapshot path.")
    parser.add_argument("--oewn", type=Path, default=None, help="OEWN JSON release path.")
    parser.add_argument(
        "--source-version", default="local-snapshot", help="Version label for provenance."
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Skip words that already have enrichment (continue an interrupted run).",
    )
    parser.add_argument("--limit", type=int, default=None, help="Enrich at most N words.")
    parser.add_argument(
        "--batch-size",
        type=int,
        default=25,
        help="Commit after this many words (resumability granularity).",
    )
    parser.add_argument(
        "--report", type=Path, default=None, help="Write JSON coverage report here."
    )
    parser.add_argument(
        "--ensure-schema",
        action="store_true",
        default=True,
        help="Create tables if missing before enriching (default: on).",
    )
    parser.set_defaults(func=_run)


def _run(args: argparse.Namespace) -> int:
    if args.wiktionary is None and args.oewn is None:
        print("error: provide at least one of --wiktionary / --oewn", flush=True)
        return 2

    engine = get_engine()
    if getattr(args, "ensure_schema", True):
        Base.metadata.create_all(engine)

    sources = EnrichmentSources.from_files(
        wiktionary_path=args.wiktionary,
        oewn_path=args.oewn,
        source_version=args.source_version,
        retrieved_at=dt.datetime.now(dt.UTC),
    )

    factory = get_session_factory()
    session = factory()
    try:
        # Enrich in batches so an interruption leaves completed words committed.
        total = enrich_all(
            session,
            sources,
            resume=args.resume,
            limit=args.limit,
            batch_size=args.batch_size,
        )
        session.commit()

        report = enrichment_coverage(session)
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    print(
        "Enrichment: "
        f"enriched={total.words_enriched} changed={total.words_changed} "
        f"skipped_unchanged={total.words_skipped_unchanged} "
        f"without_source={total.words_without_source}"
    )
    print(
        "Coverage: "
        f"etymology={report.with_etymology}/{report.total_words} "
        f"({report.etymology_coverage:.0%}) "
        f"relations={report.with_relations}/{report.total_words} "
        f"({report.relations_coverage:.0%}) "
        f"pronunciation={report.with_pronunciation}/{report.total_words}"
    )
    if report.missing_etymology:
        print(f"Missing etymology: {', '.join(report.missing_etymology)}")

    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")
        print(f"Wrote coverage report to {args.report}")

    return 0
