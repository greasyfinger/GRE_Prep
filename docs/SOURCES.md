# Sources and provenance

## Vocabulary catalog

Initial source: `https://www.vocabmountain.fun/data/vocab.json` for one-time local development import.

Previously observed snapshot:

- 1,020 records, 34 groups of 30.
- 1,019 unique normalized words.
- `cumbersome` occurs in groups 11 and 22.
- Fields: word, slug, group, pronunciation URL, definitions.
- Definition fields: part of speech, definition, example, synonyms.

Keep acquisition, normalization, validation, and database population separate. Do not commit the raw dataset or distribute it until rights are confirmed.

## Etymology and pronunciation

Use structured Wiktionary extraction, preferably a pinned Kaikki/Wiktextract JSONL snapshot for catalog-scale enrichment:

- `https://kaikki.org/dictionary/rawdata.html`
- `https://dumps.wikimedia.org/enwiktionary/`
- `https://en.wiktionary.org/w/api.php` only for bounded development fallback.

English Wiktionary content is CC BY-SA 4.0. Retain canonical page URL, license, page/revision ID when available, retrieval time, raw/extracted hash, and extractor version. Keep ShareAlike-derived text distinguishable from first-party/generated prose.

If etymology is absent, try only a source-supported lemma. Otherwise show “No verified etymology available.”

## Lexical relationships

Use pinned Open English WordNet 2025 data through the `wn` Python package or its JSON release:

- `https://github.com/globalwordnet/english-wordnet`
- `https://en-word.net/static/english-wordnet-2025-json.zip`

Use it for senses, examples, synsets, antonyms, hypernyms, and related terms. Preserve the Princeton WordNet notice and Open English WordNet CC BY 4.0 attribution.

## Facts and generated content

Do not add a generic trivia scraper. Build memorable facts from verified etymology and lexical relationships, then let the tutor phrase a teaching hook. Generated examples, mnemonics, and explanations are labeled generated. Quotations, cultural claims, and historical anecdotes require their own cited curated source.

## Normalized provenance

Every factual record stores:

- source and source version
- canonical URL
- license identifier and URL
- retrieval timestamp
- source revision when available
- content hash
- normalizer/extractor version

Live source access is never required for normal tests or the core study flow.
