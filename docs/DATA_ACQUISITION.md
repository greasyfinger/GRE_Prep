# Dataset acquisition — verified source shapes (2026-08, probed live)

Single command target: `make setup` → up → acquire (cached in ./data) → import → enrich.
Acquisition script: scripts/acquire_datasets.py (stdlib only; runs on host, writes ./data).

## 1) Vocab catalog
URL: https://www.vocabmountain.fun/data/vocab.json
Shape: a BARE JSON LIST of 1020 items. Each item already matches the importer's
per-word contract: {word, slug, group, pronunciation_url, definitions:[{part_of_speech, definition, example, synonyms}]}.
Findings from live probe:
- 1020 items; all POS in {verb,adjective,noun,adverb} (all allowed).
- all slugs pass ^[a-z0-9]+(?:-[a-z0-9]+)*$ ; NO duplicate slugs.
- exactly 1 definition has empty text -> would fail SourceDefinition min_length=1.
Transform needed:
- wrap list into {provenance, words:[...]} (SourceDocument in
  backend/app/catalog/source_schema.py). provenance requires:
  source, source_version, canonical_url(http), license, license_url(http),
  retrieved_at(UTC iso), normalizer_version. (source_revision optional)
- DROP any definition whose stripped text is empty; drop a word if it ends with
  zero definitions (SourceWord.definitions min_length=1).
Output: ./data/catalog.json

## 2) Etymology (Kaikki / English Wiktionary) — PER-WORD, no bulk dump
Per-word URL: https://kaikki.org/dictionary/English/meaning/<c0>/<c0c1>/<word>.jsonl
  e.g. abate -> .../meaning/a/ab/abate.jsonl  (a small file, tens of KB)
Each per-word file is line-delimited JSON (one entry per word/POS). We fetch
ONLY catalog words that are not already cached with etymology, and append them
to ./data/etymology.jsonl. The multi-GB full English dump is NOT downloaded.
The Kaikki adapter (backend/app/enrichment/wiktionary.py, KaikkiEntry) is
extra="ignore" and reads: word, pos, lang/lang_code, page_id, etymology_text,
sounds[], senses[]. NO transform needed — raw matching lines validate as-is.
Filter to English via lang/lang_code == en/english.
Incremental: re-running only fetches words added since last run; a word with no
verified etymology (404 or no etymology_text) is reported, not fabricated.
Output: ./data/etymology.jsonl

## 3) Lexical relations (Open English WordNet 2025 JSON)
URL: https://en-word.net/static/english-wordnet-2025-json.zip  (~10 MB)
The zip is NOT the {lexicon, entries, synsets} shape the OEWN adapter expects.
It is split across many members:
- entries-<0,a..z>.json : { lemma: { pos_code: { "sense": [{id, synset}] } } }
- <lexname>.json (adj.all, adj.pert, adj.ppl, adv.all, noun.*, verb.*, frames.json):
  synset-id-keyed dicts: { "<synset-id>": { definition:[...], example:[...],
  members:[...], partOfSpeech:"a|n|v|r|s", <relType>:[<target-synset-id>...] } }
  Relation keys seen: hypernym, hyponym, antonym, similar, also, attribute,
  domain_topic, etc. (values are arrays of target synset ids).
Transform to backend/app/enrichment/oewn.py OewnRelease shape:
- lexicon: synthesize {id:"oewn", label:"Open English WordNet", version:"2025",
  language:"en", license:"CC BY 4.0", url:"https://en-word.net/", citation:"2025"}
- entries: flatten entries-*.json -> list of {lemma, pos, senses:[{id, synset}]}
  (pos = the pos_code key: a/n/v/r/s)
- synsets: from all lexname files -> list of {id, pos:partOfSpeech,
  definition: definition[0] if any else "", examples: example[] ,
  members:[...], relations: for each relType in
  {hypernym,hyponym,antonym,similar,also,related} present, emit one
  {relType, target} per target id in that array}
  (adapter's _RELATION_MAP keeps only hypernym/hyponym/antonym/similar/also/
  related; others are ignored, so we can skip attribute/domain_topic.)
Output: ./data/oewn.json  (single merged JSON object)

## Load (inside backend container; persists in gre_data volume)
python -m app.cli import-fixture /data-src/catalog.json
python -m app.cli enrich --wiktionary /data-src/etymology.jsonl --oewn /data-src/oewn.json --resume

## Caching
Each acquisition step must be skipped if its ./data output already exists, so a
re-run of `make setup` is fast. Provide --force to re-acquire.
