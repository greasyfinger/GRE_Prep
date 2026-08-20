# Deterministic test fixtures

These files are **original, hand-authored** test data created for this
repository's tests. They are intentionally tiny and do **not** contain, mirror,
or derive from any third-party dataset (see `docs/SOURCES.md`). They are safe to
commit; the catalog fixtures are released under CC0 as declared in each file's
`provenance` block.

The real Vocab Mountain catalog, the Kaikki/Wiktextract snapshot, and the Open
English WordNet release are all acquired at runtime by source adapters and are
never committed. The enrichment fixtures below are original prose written in the
*shape* of those sources purely to exercise the adapters offline.

## Files

| File | Purpose |
| --- | --- |
| `vocabulary.json` | Valid catalog spanning two groups. Includes definitions, examples, synonyms, pronunciation URLs, and a full provenance envelope. Contains the same normalized word (`abate`) in two groups under distinct slugs (`abate`, `abate-2`) to model the documented cross-group duplicate case. |
| `vocabulary.duplicate.json` | Reuses one `slug` (`abate`) across two records. Exercises the importer's duplicate-slug rejection path. |
| `vocabulary.malformed.json` | Multiple contract violations: blank word, empty definitions, `group: 0`, a bad pronunciation URL, and an unknown part of speech (`gerund`). Exercises importer failure handling. |
| `wiktionary.jsonl` | Kaikki/Wiktextract-shaped JSONL: one word/POS/language entry per line. Covers multiple English etymologies for one word (`abate` verb + legal noun), a non-English row to be filtered out, a source-declared `form_of` lemma (`abated`→`abate`), a word with pronunciation but no etymology (`candor`), and IPA + audio metadata. Original prose. Parsed by `backend/app/enrichment/wiktionary.py`. |
| `oewn.json` | Open English WordNet JSON-release shape: `lexicon` metadata (version `2025`, CC BY 4.0), `entries` (lemma→senses), and `synsets` (definition, examples, members, relations). Covers multi-sense/POS ambiguity (`quell`, `gregarious`), synonyms (synset co-members), hypernyms, antonyms, and `similar`→`related` relations. Original prose. Parsed by `backend/app/enrichment/oewn.py`. |

## Contract

The shape is defined and validated by
`backend/app/catalog/source_schema.py` (`SourceDocument`). Contract tests live in
`backend/tests/contracts/`.
