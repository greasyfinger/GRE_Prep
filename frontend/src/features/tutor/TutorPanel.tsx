/**
 * Tutor panel (P4-007).
 *
 * Offers the bounded tutor actions for a word. Every generated artifact is
 * clearly labeled "Generated" (distinct from imported/sourced facts), citations
 * are keyboard-accessible links, loading is announced, a repeated (cached)
 * request is marked, and — critically — tutor failure renders an inline
 * fallback that never blocks the learner's rating/review flow.
 */
import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import {
  Badge,
  Button,
  ButtonGroup,
  Content,
  Flex,
  Heading,
  InlineAlert,
  Link,
  ProgressCircle,
  Text,
  View,
} from '@adobe/react-spectrum';
import { askTutor, type TutorActionName, type TutorResponse } from '../../api/tutor';

const ACTIONS: { key: TutorActionName; label: string }[] = [
  { key: 'explain', label: 'Explain simply' },
  { key: 'etymology', label: 'Etymology' },
  { key: 'examples', label: 'Examples' },
  { key: 'compare', label: 'Compare' },
  { key: 'mnemonic', label: 'Mnemonic' },
  { key: 'quiz', label: 'Quiz me' },
];

export function TutorPanel({ slug }: { slug: string }) {
  const [activeAction, setActiveAction] = useState<TutorActionName | null>(null);

  const mutation = useMutation({
    mutationFn: (action: TutorActionName) => askTutor(slug, action),
  });

  const run = (action: TutorActionName) => {
    setActiveAction(action);
    mutation.mutate(action);
  };

  return (
    <View
      data-testid="tutor-panel"
      borderWidth="thin"
      borderColor="dark"
      borderRadius="medium"
      padding="size-200"
      marginTop="size-300"
    >
      <Heading level={3}>Tutor</Heading>
      <Text>
        Ask for a generated explanation, examples, or a quiz. Generated content is
        clearly labeled and never replaces the sourced facts above.
      </Text>

      <ButtonGroup marginTop="size-150">
        {ACTIONS.map((a) => (
          <Button
            key={a.key}
            variant={activeAction === a.key ? 'accent' : 'secondary'}
            onPress={() => run(a.key)}
            isDisabled={mutation.isPending}
            data-testid={`tutor-action-${a.key}`}
          >
            {a.label}
          </Button>
        ))}
      </ButtonGroup>

      <View marginTop="size-200" data-testid="tutor-output">
        {mutation.isPending ? (
          <Flex alignItems="center" gap="size-100" data-testid="tutor-loading">
            <ProgressCircle aria-label="Generating tutor response" isIndeterminate size="S" />
            <Text>Generating…</Text>
          </Flex>
        ) : mutation.isError ? (
          // A transport error (rare: the API normally returns 200 with a
          // fallback envelope). Never blocks study.
          <InlineAlert variant="notice" data-testid="tutor-fallback">
            <Heading>Tutor unavailable</Heading>
            <Content>
              The tutor could not be reached. Your study progress is unaffected — keep
              rating and reviewing.
            </Content>
          </InlineAlert>
        ) : mutation.data ? (
          <TutorResult data={mutation.data} />
        ) : null}
      </View>
    </View>
  );
}

function TutorResult({ data }: { data: TutorResponse }) {
  if (!data.available || !data.response) {
    // Graceful fallback: model down / timeout / invalid output. Study is never
    // blocked; the learner simply doesn't get generated help this time.
    return (
      <InlineAlert variant="notice" data-testid="tutor-fallback">
        <Heading>Tutor unavailable</Heading>
        <Content>
          {data.error ?? 'The tutor is not available right now.'} Your study progress is
          unaffected — keep rating and reviewing.
        </Content>
      </InlineAlert>
    );
  }

  const response = data.response as Record<string, unknown>;
  const citations = (response.citations as Citation[] | undefined) ?? [];

  return (
    <View data-testid="tutor-generated">
      <Flex gap="size-100" alignItems="center" wrap marginBottom="size-100">
        {/* Every generated item is labeled. */}
        <Badge variant="purple" aria-label="Generated content">
          Generated
        </Badge>
        {data.cached ? (
          <Badge variant="neutral" aria-label="Cached result">
            Cached
          </Badge>
        ) : null}
      </Flex>

      <TutorBody action={data.action} response={response} />

      {citations.length > 0 ? (
        <View marginTop="size-150" data-testid="tutor-citations">
          <Heading level={4}>Sources</Heading>
          <ul>
            {citations.map((c, i) => (
              <li key={i}>
                <Link>
                  <a
                    href={c.canonical_url}
                    target="_blank"
                    rel="noreferrer noopener"
                    aria-label={`Source: ${c.source_name} (${c.license})`}
                  >
                    {c.source_name} — {c.license}
                  </a>
                </Link>
              </li>
            ))}
          </ul>
        </View>
      ) : null}
    </View>
  );
}

interface Citation {
  source_name: string;
  canonical_url: string;
  license: string;
}

function TutorBody({ action, response }: { action: string; response: Record<string, unknown> }) {
  if (action === 'examples' && Array.isArray(response.examples)) {
    return (
      <ul>
        {(response.examples as string[]).map((ex, i) => (
          <li key={i}>{ex}</li>
        ))}
      </ul>
    );
  }
  if (action === 'quiz' && Array.isArray(response.options)) {
    const options = response.options as string[];
    return (
      <View>
        <Content>{String(response.question ?? '')}</Content>
        <ol>
          {options.map((o, i) => (
            <li key={i}>{o}</li>
          ))}
        </ol>
      </View>
    );
  }
  if (action === 'compare') {
    return (
      <Content>
        <strong>{String(response.other_word ?? '')}:</strong>{' '}
        {String(response.distinction ?? '')}
      </Content>
    );
  }
  if (action === 'mnemonic') {
    return (
      <View>
        <Content>{String(response.mnemonic ?? '')}</Content>
        <Text UNSAFE_style={{ fontStyle: 'italic' }}>{String(response.rationale ?? '')}</Text>
      </View>
    );
  }
  // explain / etymology
  return <Content>{String(response.explanation ?? '')}</Content>;
}
