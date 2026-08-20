/**
 * Accessible source attribution for a factual enrichment record.
 *
 * Every displayed factual enrichment (etymology, pronunciation, lexical
 * relation) must clearly show its source and license (docs/PRODUCT.md ->
 * "clearly distinguish imported facts, sourced enrichment, and generated
 * pedagogy"). The badge announces the source to assistive tech; the license is
 * a keyboard-focusable link to the license text.
 */
import { Badge, Flex, Link, Text } from '@adobe/react-spectrum';

export function SourceAttribution({
  sourceName,
  license,
  licenseUrl,
  canonicalUrl,
}: {
  sourceName: string;
  license: string;
  licenseUrl: string;
  canonicalUrl?: string | null;
}) {
  return (
    <Flex
      gap="size-100"
      alignItems="center"
      wrap
      data-testid="source-attribution"
      UNSAFE_style={{ fontSize: '0.85em' }}
    >
      <Badge variant="seafoam" aria-label={`Sourced from ${sourceName}`}>
        Sourced · {sourceName}
      </Badge>
      <Text>
        <Link>
          <a href={licenseUrl} target="_blank" rel="noreferrer noopener" aria-label={`License: ${license}`}>
            {license}
          </a>
        </Link>
      </Text>
      {canonicalUrl ? (
        <Text>
          <Link>
            <a href={canonicalUrl} target="_blank" rel="noreferrer noopener">
              source
            </a>
          </Link>
        </Text>
      ) : null}
    </Flex>
  );
}
