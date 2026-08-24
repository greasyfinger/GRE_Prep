/**
 * Renders a word's revealed content.
 *
 * Attribution policy (docs/UI_TUTOR_PLAN.md W2):
 *   - NO inline provenance badges in the learning flow.
 *   - ALL source + license attribution is collected and placed in a single
 *     collapsed <details> "Sources & licenses" at the bottom of the card.
 *   - Etymology text is sanitized to strip raw non-Latin script.
 *   - Multiple pronunciations: IPA + audio player per entry, no attribution block.
 *   - Definitions: part-of-speech + definition + synonyms, no source chip.
 */
import { Content, Divider, Flex, Heading, Text, View } from '@adobe/react-spectrum';
import type { WordDetail } from '../../api/catalog';
import { sanitizeEtymology } from './etymology';

// ─── Types ───────────────────────────────────────────────────────────────────

interface SourceEntry {
  key: string;
  sourceName: string;
  license: string;
  licenseUrl?: string | null;
  canonicalUrl?: string | null;
}

// ─── Helper: collect all attribution entries from word data ──────────────────

function collectSources(word: WordDetail): SourceEntry[] {
  // Dedup by sourceName + licenseUrl: same source may appear in multiple
  // sections (pronunciation + etymology both from Wiktionary).  We keep the
  // most informative entry (prefer the one that has a canonicalUrl).
  const byKey = new Map<string, SourceEntry>();

  function add(entry: Omit<SourceEntry, 'key'>) {
    // key on source + license URL so that same source/license always merges
    const key = `${entry.sourceName}|${entry.licenseUrl ?? entry.license}`;
    const existing = byKey.get(key);
    if (!existing) {
      byKey.set(key, { key, ...entry });
    } else if (!existing.canonicalUrl && entry.canonicalUrl) {
      // Upgrade to the entry that has a canonical URL
      byKey.set(key, { ...existing, canonicalUrl: entry.canonicalUrl });
    }
  }

  for (const d of word.definitions ?? []) {
    add({ sourceName: d.source_name, license: d.license, licenseUrl: undefined, canonicalUrl: null });
  }
  for (const e of word.examples ?? []) {
    add({ sourceName: e.source_name, license: e.license, licenseUrl: undefined, canonicalUrl: null });
  }
  for (const p of word.pronunciations ?? []) {
    add({ sourceName: p.source_name, license: p.license, licenseUrl: p.license_url, canonicalUrl: null });
  }
  for (const e of word.etymologies ?? []) {
    add({ sourceName: e.source_name, license: e.license, licenseUrl: e.license_url, canonicalUrl: e.canonical_url });
  }
  for (const r of word.relations ?? []) {
    if (r.source_name && r.license) {
      add({ sourceName: r.source_name, license: r.license, licenseUrl: r.license_url, canonicalUrl: r.canonical_url });
    }
  }

  return [...byKey.values()];
}

// ─── Sub-components ──────────────────────────────────────────────────────────

function SourcesDisclosure({ word }: { word: WordDetail }) {
  const sources = collectSources(word);
  if (sources.length === 0) return null;

  return (
    <View marginTop="size-300" data-testid="sources-disclosure">
      {/* Native <details> for zero-dep collapsed disclosure */}
      <details>
        <summary
          style={{
            cursor: 'pointer',
            fontSize: '0.8em',
            color: 'var(--spectrum-alias-text-color-secondary, #6e6e6e)',
            userSelect: 'none',
          }}
        >
          Sources &amp; licenses
        </summary>
        <View
          marginTop="size-100"
          UNSAFE_style={{ fontSize: '0.8em', color: 'var(--spectrum-alias-text-color-secondary, #6e6e6e)' }}
          data-testid="sources-disclosure-content"
        >
          {sources.map((s) => (
            <Flex key={s.key} gap="size-100" alignItems="center" wrap marginBottom="size-50">
              <Text>{s.sourceName}</Text>
              <Text>·</Text>
              {s.licenseUrl ? (
                <a
                  href={s.licenseUrl}
                  target="_blank"
                  rel="noreferrer noopener"
                  aria-label={`License: ${s.license}`}
                >
                  {s.license}
                </a>
              ) : (
                <Text>{s.license}</Text>
              )}
              {s.canonicalUrl ? (
                <>
                  <Text>·</Text>
                  <a href={s.canonicalUrl} target="_blank" rel="noreferrer noopener">
                    source
                  </a>
                </>
              ) : null}
            </Flex>
          ))}
        </View>
      </details>
    </View>
  );
}

type Relation = NonNullable<WordDetail['relations']>[number];

const RELATION_LABELS: Record<string, string> = {
  synonym: 'Synonyms',
  antonym: 'Antonyms',
  hypernym: 'Broader terms',
  hyponym: 'Narrower terms',
  related: 'Related',
};

function RelationGroups({ relations }: { relations: Relation[] }) {
  const byKind = new Map<string, Relation[]>();
  for (const r of relations) {
    const list = byKind.get(r.kind) ?? [];
    list.push(r);
    byKind.set(r.kind, list);
  }
  return (
    <>
      {[...byKind.entries()].map(([kind, list]) => {
        const first = list[0];
        if (!first) return null;
        return (
          <View key={kind} marginTop="size-100">
            <Text>
              <strong>{RELATION_LABELS[kind] ?? kind}:</strong>{' '}
              {list.map((r) => r.target_lemma).join(', ')}
            </Text>
          </View>
        );
      })}
    </>
  );
}

// ─── Main component ──────────────────────────────────────────────────────────

export function WordReveal({ word }: { word: WordDetail }) {
  const etymologies = word.etymologies ?? [];
  const pronunciations = word.pronunciations ?? [];
  const relations = word.relations ?? [];

  return (
    <View data-testid="word-reveal">
      <Heading level={2}>{word.word}</Heading>

      {/* Top-level pronunciation audio (legacy Polly URL) */}
      {word.pronunciation_url ? (
        <View marginTop="size-100">
          {/* eslint-disable-next-line jsx-a11y/media-has-caption */}
          <audio
            controls
            src={word.pronunciation_url}
            aria-label={`Pronunciation audio for ${word.word}`}
            data-testid="pronunciation-audio"
          />
        </View>
      ) : null}

      {/* Definitions: part-of-speech + definition + synonyms, no source chip */}
      {(word.definitions ?? []).map((d, i) => (
        <View key={i} marginTop="size-200">
          <Text UNSAFE_style={{ fontStyle: 'italic' }}>{d.part_of_speech}</Text>
          <Content>{d.definition}</Content>
          {d.synonyms && d.synonyms.length > 0 ? (
            <Text>Synonyms: {d.synonyms.join(', ')}</Text>
          ) : null}
        </View>
      ))}

      {/* Examples: clean text, no source badge */}
      {word.examples && word.examples.length > 0 ? (
        <>
          <Divider size="S" marginY="size-200" />
          <Heading level={3}>Examples</Heading>
          {word.examples.map((e, i) => (
            <View key={i} marginTop="size-100">
              <Text>&quot;{e.text}&quot;</Text>
            </View>
          ))}
        </>
      ) : null}

      {/* Pronunciations: IPA + audio player per entry, no attribution block */}
      {pronunciations.length > 0 ? (
        <View marginTop="size-200" data-testid="pronunciation-section">
          <Heading level={3}>Pronunciation</Heading>
          {pronunciations.map((p, i) => (
            <View key={i} marginTop="size-100">
              <Flex gap="size-100" alignItems="center" wrap>
                {p.ipa ? <Text>{p.ipa}</Text> : null}
                {p.audio_url ? (
                  /* eslint-disable-next-line jsx-a11y/media-has-caption */
                  <audio
                    controls
                    src={p.audio_url}
                    aria-label={`Pronunciation audio for ${word.word}`}
                    data-testid="pronunciation-audio-wikt"
                  />
                ) : null}
              </Flex>
            </View>
          ))}
        </View>
      ) : null}

      {/* Etymology: sanitized text (non-Latin script stripped), no attribution block */}
      {etymologies.length > 0 ? (
        <View marginTop="size-200" data-testid="etymology-section">
          <Heading level={3}>Etymology</Heading>
          {etymologies.map((e, i) => (
            <View key={i} marginTop="size-100">
              <Content>{sanitizeEtymology(e.text)}</Content>
            </View>
          ))}
        </View>
      ) : null}

      {/* Relations: clean list, no attribution block */}
      {relations.length > 0 ? (
        <View marginTop="size-200" data-testid="relations-section">
          <Heading level={3}>Related words</Heading>
          <RelationGroups relations={relations} />
        </View>
      ) : null}

      {/* Collapsed attribution disclosure — satisfies CC-BY-SA / CC-BY requirements */}
      <SourcesDisclosure word={word} />
    </View>
  );
}
