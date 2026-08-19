# Deterministic test fixtures

These files are **original, hand-authored** vocabulary data created for this
repository's tests. They are intentionally tiny and do **not** contain, mirror,
or derive from any third-party dataset (see `docs/SOURCES.md`). They are safe to
commit and are released under CC0 as declared in each file's `provenance` block.

The real Vocab Mountain catalog is acquired at runtime by a source adapter and
is never committed.

## Files

| File | Purpose |
| --- | --- |
| `vocabulary.json` | Valid catalog spanning two groups. Includes definitions, examples, synonyms, pronunciation URLs, and a full provenance envelope. Contains the same normalized word (`abate`) in two groups under distinct slugs (`abate`, `abate-2`) to model the documented cross-group duplicate case. |
| `vocabulary.duplicate.json` | Reuses one `slug` (`abate`) across two records. Exercises the importer's duplicate-slug rejection path. |
| `vocabulary.malformed.json` | Multiple contract violations: blank word, empty definitions, `group: 0`, a bad pronunciation URL, and an unknown part of speech (`gerund`). Exercises importer failure handling. |

## Contract

The shape is defined and validated by
`backend/app/catalog/source_schema.py` (`SourceDocument`). Contract tests live in
`backend/tests/contracts/`.
