/**
 * Renders a word's revealed content: definitions and examples, each labeled
 * with its source so imported/curated facts are clearly distinguished from
 * (later) generated pedagogy.
 */
import { Badge, Content, Divider, Flex, Heading, Text, View } from '@adobe/react-spectrum';
import type { WordDetail } from '../../api/catalog';

export function WordReveal({ word }: { word: WordDetail }) {
  return (
    <View data-testid="word-reveal">
      <Heading level={2}>{word.word}</Heading>
      {word.pronunciation_url ? (
        <Text>
          <a href={word.pronunciation_url}>Pronunciation</a>
        </Text>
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
              <Text>“{e.text}”</Text>{' '}
              <Badge variant="info" aria-label={`Source: ${e.source_name}`}>
                Imported
              </Badge>
            </View>
          ))}
        </>
      ) : null}
    </View>
  );
}
