/**
 * Motivation cards with honest provenance labeling.
 *
 * The product requires "one sourced or clearly generated motivation card" and
 * that the UI clearly distinguish imported facts, sourced enrichment, and
 * generated pedagogy (docs/PRODUCT.md). Each card is labeled by kind:
 * - progress: first-party factual status (no badge claiming a source).
 * - sourced: shows a source attribution badge + license link.
 * - generated: shows a "Generated" badge and the model name.
 */
import { Badge, Flex, Heading, Text, View } from '@adobe/react-spectrum';
import type { MotivationCard } from '../../api/analytics';
import { SourceAttribution } from '../study/SourceAttribution';

function KindBadge({ card }: { card: MotivationCard }) {
  if (card.kind === 'sourced') {
    return null; // SourceAttribution below carries the labeling.
  }
  if (card.kind === 'generated' || card.generated) {
    return (
      <Badge variant="indigo" aria-label="Generated content">
        Generated{card.model_name ? ` · ${card.model_name}` : ''}
      </Badge>
    );
  }
  return (
    <Badge variant="neutral" aria-label="Your progress">
      Your progress
    </Badge>
  );
}

export function MotivationCards({ cards }: { cards: MotivationCard[] }) {
  if (cards.length === 0) {
    return null;
  }
  return (
    <Flex direction="column" gap="size-200" data-testid="motivation-cards">
      {cards.map((card, index) => (
        <View
          key={`${card.kind}-${index}`}
          backgroundColor="gray-100"
          borderWidth="thin"
          borderColor="gray-300"
          borderRadius="medium"
          padding="size-250"
          data-testid={`motivation-card-${card.kind}`}
        >
          <Flex direction="column" gap="size-100">
            <Flex justifyContent="space-between" alignItems="center" gap="size-100" wrap>
              <Heading level={4} margin={0}>
                {card.headline}
              </Heading>
              <KindBadge card={card} />
            </Flex>
            <Text>{card.body}</Text>
            {card.kind === 'sourced' && card.source_name && card.license && card.license_url ? (
              <SourceAttribution
                sourceName={card.source_name}
                license={card.license}
                licenseUrl={card.license_url}
                canonicalUrl={card.canonical_url}
              />
            ) : null}
          </Flex>
        </View>
      ))}
    </Flex>
  );
}
