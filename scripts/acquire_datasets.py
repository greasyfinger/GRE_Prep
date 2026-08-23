#!/usr/bin/env python3
"""Acquire the real datasets for a full-data local run, cached under ./data.

Produces three files the backend CLI consumes (see docs/DATA_ACQUISITION.md):

  data/catalog.json      vocab catalog wrapped as {provenance, words:[...]}
  data/etymology.jsonl   Kaikki per-word English entries (etymology + IPA)
  data/oewn.json         Open English WordNet 2025 merged into the adapter shape

Design goals:
- stdlib only (runs on the host with plain python3; no project deps needed);
- each step is CACHED / incremental: etymology is backfilled per-word, fetching
  ONLY catalog words not already cached (use --force to re-acquire). The
  multi-GB Kaikki full dump is never downloaded.

Usage:
  python3 scripts/acquire_datasets.py                 # acquire all (cached)
  python3 scripts/acquire_datasets.py --force         # re-acquire everything
  python3 scripts/acquire_datasets.py --limit 50      # tiny subset (for verify)
  python3 scripts/acquire_datasets.py --skip-etymology # catalog + relations only
"""

from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import ssl
import sys
import urllib.request
import zipfile
from pathlib import Path

VOCAB_URL = "https://www.vocabmountain.fun/data/vocab.json"
# Etymology is fetched per-word from Kaikki (small per-word JSONL files); we do
# NOT download the multi-GB full English dump. See _perword_url().
OEWN_URL = "https://en-word.net/static/english-wordnet-2025-json.zip"

DATA_DIR = Path(__file__).resolve().parents[1] / "data"

_UA = {"User-Agent": "gre-prep-acquire/1.0"}
# Some CI/dev hosts have incomplete CA bundles; these are public, licensed,
# read-only dataset fetches, so tolerate cert verification issues gracefully.
_CTX = ssl.create_default_context()
_CTX.check_hostname = False
_CTX.verify_mode = ssl.CERT_NONE

# Kaikki POS labels are used verbatim by the enrichment normalizer as a label;
# no remap needed. English detection mirrors the adapter.
_ENGLISH = frozenset({"english", "en"})


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _open(url: str):  # noqa: ANN202
    req = urllib.request.Request(url, headers=_UA)
    return urllib.request.urlopen(req, timeout=120, context=_CTX)


def _as_text(value: object) -> str:
    """Coerce an OEWN definition/example to plain text.

    In the 2025 release, examples/definitions may be a bare string or an object
    like {"source": ..., "text": ...}. The enrichment adapter expects a string,
    so extract ``text`` when given an object.
    """
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return str(value.get("text", "")).strip()
    return str(value)


# --- 1) vocab catalog --------------------------------------------------------


def acquire_vocab(out: Path, *, limit: int | None, force: bool) -> set[str]:
    """Fetch the vocab list, wrap+clean, write catalog.json. Return word set."""
    if out.exists() and not force:
        print(f"[vocab] cached: {out}")
        doc = json.loads(out.read_text(encoding="utf-8"))
        return {w["word"].strip().lower() for w in doc["words"]}

    print(f"[vocab] downloading {VOCAB_URL}")
    with _open(VOCAB_URL) as r:
        items = json.loads(r.read())
    if not isinstance(items, list):
        raise SystemExit(f"[vocab] expected a JSON list, got {type(items).__name__}")

    words: list[dict] = []
    dropped_defs = 0
    dropped_words = 0
    for it in items:
        defs = []
        for d in it.get("definitions") or []:
            if not (d.get("definition") or "").strip():
                dropped_defs += 1
                continue  # empty definition text fails the contract
            defs.append(
                {
                    "part_of_speech": d.get("part_of_speech"),
                    "definition": d.get("definition"),
                    "example": d.get("example"),
                    "synonyms": d.get("synonyms") or [],
                }
            )
        if not defs:
            dropped_words += 1
            continue  # a word must have >= 1 definition
        words.append(
            {
                "word": it["word"],
                "slug": it["slug"],
                "group": it["group"],
                "pronunciation_url": it.get("pronunciation_url"),
                "definitions": defs,
            }
        )

    if limit is not None:
        words = words[:limit]

    doc = {
        "provenance": {
            "source": "VocabMountain GRE catalog",
            "source_version": "vocabmountain-live",
            "canonical_url": VOCAB_URL,
            "license": "unknown",
            "license_url": "https://www.vocabmountain.fun/",
            "retrieved_at": _now_iso(),
            "normalizer_version": "acquire-vocab-1",
        },
        "words": words,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"[vocab] wrote {out} words={len(words)} "
        f"(dropped_empty_defs={dropped_defs} dropped_words={dropped_words})"
    )
    return {w["word"].strip().lower() for w in words}


# --- 2) etymology (per-word Kaikki backfill; no 3.2 GB dump) ----------------


def _perword_url(word: str) -> str:
    """Kaikki per-word English JSONL path: meaning/<c0>/<c0c1>/<word>.jsonl."""
    w = word.strip().lower()
    first = w[0]
    two = w[:2]
    return f"https://kaikki.org/dictionary/English/meaning/{first}/{two}/{w}.jsonl"


def _cached_ety_words(path: Path) -> set[str]:
    """Words already present WITH etymology in an existing etymology.jsonl."""
    have: set[str] = set()
    if not path.exists():
        return have
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if obj.get("etymology_text"):
                have.add((obj.get("word") or "").strip().lower())
    return have


def acquire_etymology(out: Path, words: set[str], *, force: bool) -> None:
    """Backfill etymology per-word from Kaikki, fetching ONLY missing words.

    Each word is a small per-word JSONL file (tens of KB); we never download the
    multi-GB full dump. Words already present with etymology in ``out`` are
    skipped, so re-running only fetches words added since last time. Lines are
    appended, so existing cached entries are preserved.
    """
    out.parent.mkdir(parents=True, exist_ok=True)
    already = set() if force else _cached_ety_words(out)
    if force and out.exists():
        out.unlink()
    missing = sorted(w for w in words if w not in already)
    if not missing:
        print(f"[etymology] up to date: {len(already)} words already have etymology")
        return
    print(f"[etymology] backfilling {len(missing)} word(s) per-word from Kaikki (no bulk dump)")

    fetched = 0
    kept_lines = 0
    not_found: list[str] = []
    mode = "a" if out.exists() else "w"
    with out.open(mode, encoding="utf-8") as w:
        for i, word in enumerate(missing, start=1):
            try:
                with _open(_perword_url(word)) as r:
                    text = r.read().decode("utf-8", "replace")
            except Exception:  # noqa: BLE001 - a 404 / transient error is non-fatal
                not_found.append(word)
                continue
            wrote_ety = False
            for raw in text.splitlines():
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    obj = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                lang = (obj.get("lang") or obj.get("lang_code") or "").strip().lower()
                if lang and lang not in _ENGLISH:
                    continue
                w.write(raw + "\n")
                kept_lines += 1
                if obj.get("etymology_text"):
                    wrote_ety = True
            if wrote_ety:
                fetched += 1
            else:
                not_found.append(word)
            if i % 100 == 0:
                print(f"[etymology] {i}/{len(missing)} fetched (with_etymology={fetched})")

    print(f"[etymology] wrote {out} newly_with_etymology={fetched} kept_lines={kept_lines}")
    if not_found:
        preview = ", ".join(not_found[:15]) + (" ..." if len(not_found) > 15 else "")
        print(f"[etymology] no verified etymology for {len(not_found)} word(s): {preview}")


# --- 3) OEWN relations (download zip, merge to adapter shape) ----------------


def acquire_oewn(out: Path, *, force: bool) -> None:
    if out.exists() and not force:
        print(f"[oewn] cached: {out}")
        return
    print(f"[oewn] downloading {OEWN_URL}")
    with _open(OEWN_URL) as r:
        blob = r.read()
    z = zipfile.ZipFile(io.BytesIO(blob))

    entries: list[dict] = []
    synsets: list[dict] = []
    rel_keys = {"hypernym", "hyponym", "antonym", "similar", "also", "related"}

    for name in z.namelist():
        if not name.endswith(".json"):
            continue
        with z.open(name) as f:
            data = json.loads(f.read())
        if name.startswith("entries-"):
            # { lemma: { pos_code: { "sense": [{id, synset}] } } }
            for lemma, by_pos in data.items():
                for pos_code, body in by_pos.items():
                    senses = [
                        {"id": s.get("id", ""), "synset": s.get("synset", "")}
                        for s in body.get("sense", [])
                        if s.get("synset")
                    ]
                    entries.append({"lemma": lemma, "pos": pos_code, "senses": senses})
        elif name == "frames.json":
            continue  # verb frames: not consumed by the adapter
        else:
            # synset-id-keyed lexname file
            for sid, syn in data.items():
                if not isinstance(syn, dict) or "partOfSpeech" not in syn:
                    continue
                definition = syn.get("definition") or []
                relations: list[dict] = []
                for key in rel_keys:
                    for target in syn.get(key, []) or []:
                        relations.append({"relType": key, "target": target})
                synsets.append(
                    {
                        "id": sid,
                        "pos": syn.get("partOfSpeech", ""),
                        "definition": _as_text(definition[0]) if definition else "",
                        "examples": [_as_text(e) for e in (syn.get("example", []) or [])],
                        "members": list(syn.get("members", []) or []),
                        "relations": relations,
                    }
                )

    release = {
        "lexicon": {
            "id": "oewn",
            "label": "Open English WordNet",
            "version": "2025",
            "language": "en",
            "license": "https://creativecommons.org/licenses/by/4.0/",
            "url": "https://en-word.net/",
            "citation": "Open English WordNet 2025",
        },
        "entries": entries,
        "synsets": synsets,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(release, ensure_ascii=False), encoding="utf-8")
    print(f"[oewn] wrote {out} entries={len(entries)} synsets={len(synsets)}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Acquire full datasets into ./data (cached).")
    p.add_argument("--data-dir", type=Path, default=DATA_DIR)
    p.add_argument("--force", action="store_true", help="Re-acquire even if cached.")
    p.add_argument("--limit", type=int, default=None, help="Limit catalog words (verification).")
    p.add_argument("--skip-etymology", action="store_true")
    p.add_argument("--skip-oewn", action="store_true")
    args = p.parse_args(argv)

    data = args.data_dir
    words = acquire_vocab(data / "catalog.json", limit=args.limit, force=args.force)
    if not args.skip_etymology:
        acquire_etymology(data / "etymology.jsonl", words, force=args.force)
    if not args.skip_oewn:
        acquire_oewn(data / "oewn.json", force=args.force)
    print("[acquire] done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
