/**
 * Renders a word's revealed content. Three provenance tiers are kept visually
 * and semantically distinct (docs/PRODUCT.md):
 *   - Imported facts (catalog definitions/examples): "Imported · <source>".
 *   - Sourced enrichment (etymology / pronunciation / relations): a
 *     SourceAttribution badge + license link.
 *   - Generated pedagogy (tutor output): labeled elsewhere as "Generated".
 */
import { Badge, Content, Divider, Flex, Heading, Text, View } from '@adobe/react-spectrum';
import type { WordDetail } from '../../api/catalog';
import { SourceAttribution } from './SourceAttribution';

export function WordReveal({ word }: { word: WordDetail }) {
  const etymologies = word.etymologies ?? [];
  const pronunciations = word.pronunciations ?? [];
  const relations = word.relations ?? [];

  return (
    <View data-testid="word-reveal">
      <Heading level={2}>{word.word}</Heading>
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
      {(word.definitions ?? []).map((d, i) => (
        <View key={i} marginTop="size-200">
          <Flex gap="size-100" alignItems="center" wrap>
            <Text UNSAFE_style={{ fontStyle: 'italic' }}>{d.part_of_speech}</Text>
            <Badge variant="info" aria-label={`Source: ${d.source_name}`}>
              Imported · {d.source_name}
            </Badge>
          </Flex>
          <Content>{d.definition}</Content>
          {d.synonyms && d.synonyms.length > 0 ? (
            <Text>Synonyms: {d.synonyms.join(', ')}</Text>
          ) : null}
        </View>
      ))}

      {word.examples && word.examples.length > 0 ? (
        <>
          <Divider size="S" marginY="size-200" />
          <Heading level={3}>Examples</Heading>
          {word.examples.map((e, i) => (
            <View key={i} marginTop="size-100">
              <Text>"{e.text}"</Text>{' '}
              <Badge variant="info" aria-label={`Source: ${e.source_name}`}>
                Imported
              </Badge>
            </View>
          ))}
        </>
      ) : null}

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
              <SourceAttribution
                sourceName={p.source_name}
                license={p.license}
                licenseUrl={p.license_url}
              />
            </View>
          ))}
        </View>
      ) : null}

      {etymologies.length > 0 ? (
        <View marginTop="size-200" data-testid="etymology-section">
          <Heading level={3}>Etymology</Heading>
          {etymologies.map((e, i) => (
            <View key={i} marginTop="size-100">
              <Content>{e.text}</Content>
              <SourceAttribution
                sourceName={e.source_name}
                license={e.license}
                licenseUrl={e.license_url}
                canonicalUrl={e.canonical_url}
              />
            </View>
          ))}
        </View>
      ) : null}

      {relations.length > 0 ? (
        <View marginTop="size-200" data-testid="relations-section">
          <Heading level={3}>Related words</Heading>
          <RelationGroups relations={relations} />
        </View>
      ) : null}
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
  // A single attribution per group keeps the display uncluttered while every
  // sourced fact still carries its source/license.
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
            <SourceAttribution
              sourceName={first.source_name}
              license={first.license}
              licenseUrl={first.license_url}
              canonicalUrl={first.canonical_url}
            />
          </View>
        );
      })}
    </>
  );
}
