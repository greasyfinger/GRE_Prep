/**
 * Renders a word's revealed content as a single, learning-first card.
 *
 * Design principles (deliberate, not a data dump):
 *   - The MEANING is the star: definitions sit directly under the word.
 *   - Pronunciation is ONE line: a single Listen button. Raw IPA is NOT shown
 *     in the learning flow (it is lexicographer notation, unreadable for
 *     learners); at most it is available in the collapsed Sources note.
 *   - Supporting info in learning-value order: example -> synonyms -> plain
 *     etymology -> related words.
 *   - Provenance/licenses live in ONE collapsed "Sources" line at the bottom.
 */
import { Content, Flex, Heading, Text, View } from '@adobe/react-spectrum';
import { useRef } from 'react';
import type { WordDetail } from '../../api/catalog';
import { sanitizeEtymology } from './etymology';

// ─── Pronunciation: pick ONE audio source, ignore audioless IPA rows ─────────

function pickAudioUrl(word: WordDetail): string | null {
  // Prefer the clean Polly MP3; fall back to the first Wiktionary audio clip.
  if (word.pronunciation_url) return word.pronunciation_url;
  for (const p of word.pronunciations ?? []) {
    if (p.audio_url) return p.audio_url;
  }
  return null;
}

function ListenButton({ word }: { word: WordDetail }) {
  const audioUrl = pickAudioUrl(word);
  const ref = useRef<HTMLAudioElement | null>(null);
  if (!audioUrl) return null;
  return (
    <View>
      <button
        type="button"
        onClick={() => void ref.current?.play()}
        data-testid="listen-button"
        aria-label={`Listen to the pronunciation of ${word.word}`}
        style={{
          display: 'inline-flex',
          alignItems: 'center',
          gap: '0.4rem',
          border: '1px solid var(--spectrum-global-color-gray-400)',
          borderRadius: '999px',
          background: 'var(--spectrum-global-color-gray-50)',
          color: 'var(--spectrum-global-color-gray-800)',
          padding: '0.3rem 0.8rem',
          fontSize: '0.9rem',
          cursor: 'pointer',
        }}
      >
        <span aria-hidden="true">🔊</span> Listen
      </button>
      {/* eslint-disable-next-line jsx-a11y/media-has-caption */}
      <audio ref={ref} src={audioUrl} preload="none" data-testid="pronunciation-audio" />
    </View>
  );
}

// ─── Sources: one collapsed line (license compliance, out of the flow) ───────

interface SourceEntry {
  key: string;
  sourceName: string;
  license: string;
  licenseUrl?: string | null;
  canonicalUrl?: string | null;
}

function collectSources(word: WordDetail): SourceEntry[] {
  const byKey = new Map<string, SourceEntry>();
  function add(entry: Omit<SourceEntry, 'key'>) {
    const key = `${entry.sourceName}|${entry.licenseUrl ?? entry.license}`;
    const existing = byKey.get(key);
    if (!existing) byKey.set(key, { key, ...entry });
    else if (!existing.canonicalUrl && entry.canonicalUrl)
      byKey.set(key, { ...existing, canonicalUrl: entry.canonicalUrl });
  }
  for (const d of word.definitions ?? [])
    add({ sourceName: d.source_name, license: d.license, canonicalUrl: null });
  for (const e of word.examples ?? [])
    add({ sourceName: e.source_name, license: e.license, canonicalUrl: null });
  for (const p of word.pronunciations ?? [])
    add({ sourceName: p.source_name, license: p.license, licenseUrl: p.license_url, canonicalUrl: null });
  for (const e of word.etymologies ?? [])
    add({ sourceName: e.source_name, license: e.license, licenseUrl: e.license_url, canonicalUrl: e.canonical_url });
  for (const r of word.relations ?? [])
    if (r.source_name && r.license)
      add({ sourceName: r.source_name, license: r.license, licenseUrl: r.license_url, canonicalUrl: r.canonical_url });
  return [...byKey.values()];
}

function SourcesDisclosure({ word }: { word: WordDetail }) {
  const sources = collectSources(word);
  if (sources.length === 0) return null;
  const muted = 'var(--spectrum-global-color-gray-600)';
  return (
    <View marginTop="size-300" data-testid="sources-disclosure">
      <details>
        <summary style={{ cursor: 'pointer', fontSize: '0.75rem', color: muted, userSelect: 'none' }}>
          Sources &amp; licenses
        </summary>
        <View marginTop="size-100" UNSAFE_style={{ fontSize: '0.75rem', color: muted }} data-testid="sources-disclosure-content">
          {sources.map((s) => (
            <div key={s.key} style={{ marginBottom: '0.25rem' }}>
              {s.sourceName} ·{' '}
              {s.licenseUrl ? (
                <a href={s.licenseUrl} target="_blank" rel="noreferrer noopener" aria-label={`License: ${s.license}`}>
                  {s.license}
                </a>
              ) : (
                s.license
              )}
              {s.canonicalUrl ? (
                <>
                  {' · '}
                  <a href={s.canonicalUrl} target="_blank" rel="noreferrer noopener">
                    source
                  </a>
                </>
              ) : null}
            </div>
          ))}
        </View>
      </details>
    </View>
  );
}

// ─── Related words ───────────────────────────────────────────────────────────

const RELATION_LABELS: Record<string, string> = {
  synonym: 'Synonyms',
  antonym: 'Antonyms',
  hypernym: 'Broader terms',
  hyponym: 'Narrower terms',
  related: 'Related',
};

function Chips({ items }: { items: string[] }) {
  return (
    <Flex gap="size-100" wrap>
      {items.map((t) => (
        <span
          key={t}
          style={{
            display: 'inline-block',
            padding: '0.1rem 0.55rem',
            borderRadius: '999px',
            background: 'var(--spectrum-global-color-gray-100)',
            border: '1px solid var(--spectrum-global-color-gray-300)',
            fontSize: '0.85rem',
          }}
        >
          {t}
        </span>
      ))}
    </Flex>
  );
}

// ─── Small labelled section (consistent rhythm across the card) ──────────────

function Section({ label, children, testId }: { label: string; children: React.ReactNode; testId?: string }) {
  return (
    <View marginTop="size-250" data-testid={testId}>
      <Text
        UNSAFE_style={{
          fontSize: '0.7rem',
          fontWeight: 700,
          letterSpacing: '0.06em',
          textTransform: 'uppercase',
          color: 'var(--spectrum-global-color-gray-600)',
        }}
      >
        {label}
      </Text>
      <View marginTop="size-75">{children}</View>
    </View>
  );
}

// ─── Main component ──────────────────────────────────────────────────────────

export function WordReveal({ word }: { word: WordDetail }) {
  const definitions = word.definitions ?? [];
  const examples = word.examples ?? [];
  const etymologies = word.etymologies ?? [];
  const relations = word.relations ?? [];

  const firstExample = examples[0];
  const etymologyText = etymologies[0] ? sanitizeEtymology(etymologies[0].text) : '';

  // Synonyms shown under the definitions — used to avoid repeating the same
  // lemma in the Related words section (that looked like a duplication bug).
  const definitionSynonyms = new Set(
    definitions.flatMap((d) => (d.synonyms ?? []).map((s) => s.toLowerCase())),
  );

  const relationsByKind = new Map<string, string[]>();
  for (const r of relations) {
    // Skip synonyms (already under the definition) and any lemma already shown
    // as a definition synonym, regardless of its relation kind.
    if (r.kind === 'synonym') continue;
    if (definitionSynonyms.has(r.target_lemma.toLowerCase())) continue;
    const list = relationsByKind.get(r.kind) ?? [];
    list.push(r.target_lemma);
    relationsByKind.set(r.kind, list);
  }

  return (
    <View
      data-testid="word-reveal"
      backgroundColor="gray-50"
      borderWidth="thin"
      borderColor="gray-300"
      borderRadius="medium"
      padding="size-300"
    >
      {/* Header: word + one Listen control on the same line */}
      <Flex justifyContent="space-between" alignItems="center" gap="size-200" wrap>
        <Heading level={2} margin={0} UNSAFE_style={{ fontSize: '1.9rem' }}>
          {word.word}
        </Heading>
        <ListenButton word={word} />
      </Flex>

      {/* Meaning: the star. Each sense = pos + definition + synonym chips. */}
      {definitions.map((d, i) => (
        <View key={i} marginTop={i === 0 ? 'size-200' : 'size-250'}>
          <Text UNSAFE_style={{ fontStyle: 'italic', color: 'var(--spectrum-global-color-gray-700)' }}>
            {d.part_of_speech}
          </Text>
          <Content>
            <Text UNSAFE_style={{ fontSize: '1.05rem' }}>{d.definition}</Text>
          </Content>
          {d.synonyms && d.synonyms.length > 0 ? (
            <View marginTop="size-100">
              <Chips items={d.synonyms} />
            </View>
          ) : null}
        </View>
      ))}

      {firstExample ? (
        <Section label="Example" testId="example-section">
          <Text UNSAFE_style={{ fontStyle: 'italic' }}>&ldquo;{firstExample.text}&rdquo;</Text>
        </Section>
      ) : null}

      {etymologyText.trim() ? (
        <Section label="Word origin" testId="etymology-section">
          <Text>{etymologyText}</Text>
        </Section>
      ) : null}

      {relationsByKind.size > 0 ? (
        <Section label="Related words" testId="relations-section">
          <Flex direction="column" gap="size-100">
            {[...relationsByKind.entries()].map(([kind, lemmas]) => (
              <Flex key={kind} gap="size-100" alignItems="center" wrap>
                <Text UNSAFE_style={{ fontSize: '0.85rem', color: 'var(--spectrum-global-color-gray-600)', minWidth: '5rem' }}>
                  {RELATION_LABELS[kind] ?? kind}
                </Text>
                <Chips items={lemmas} />
              </Flex>
            ))}
          </Flex>
        </Section>
      ) : null}

      <SourcesDisclosure word={word} />
    </View>
  );
}
