/**
 * Backlog page — Learn-like re-study view for words the learner has manually
 * moved to Backlog.  No judge, no grading.  Each word is shown with its full
 * reveal and a "Return to Learned" button that calls POST /study/backlog with
 * direction=to_learned, removing the word from the Backlog section.
 */
import { useCallback, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Button,
  Content,
  Flex,
  Heading,
  InlineAlert,
  Text,
  View,
} from '@adobe/react-spectrum';
import { fetchWord } from '../../api/catalog';
import { fetchSection, moveBacklog } from '../../api/study';
import { ApiError, NetworkError } from '../../api/client';
import { BackendUnavailable, EmptyState, ErrorState, LoadingState } from '../../components/states';
import { SectionCard } from '../../components/Card';
import { WordReveal } from '../study/WordReveal';

export function BacklogPage() {
  const queryClient = useQueryClient();

  // Current cursor into the backlog list (index into items[]).
  const [cursor, setCursor] = useState(0);

  const sectionQuery = useQuery({
    queryKey: ['section', 'backlog'],
    queryFn: ({ signal }) => fetchSection('backlog', { limit: 50 }, signal),
  });

  const currentItem = sectionQuery.data?.items[cursor] ?? null;

  const wordQuery = useQuery({
    queryKey: ['word', currentItem?.slug],
    queryFn: ({ signal }) => fetchWord(currentItem!.slug, signal),
    enabled: currentItem != null,
  });

  const returnMutation = useMutation({
    mutationFn: () =>
      moveBacklog({
        word_id: currentItem!.id,
        direction: 'to_learned',
      }),
    onSuccess: () => {
      // Invalidate the backlog list and section counts so both refresh.
      void queryClient.invalidateQueries({ queryKey: ['section', 'backlog'] });
      void queryClient.invalidateQueries({ queryKey: ['pileCounts'] });
      // Stay at the same cursor index; list shrinks so the next word slides in.
      // If we were at the last item, step back one.
      setCursor((prev) => {
        const newTotal = (sectionQuery.data?.total ?? 1) - 1;
        return prev >= newTotal ? Math.max(0, newTotal - 1) : prev;
      });
    },
  });

  const handleReturnToLearned = useCallback(() => {
    if (returnMutation.isPending) return;
    returnMutation.mutate();
  }, [returnMutation]);

  const handleNext = useCallback(() => {
    const total = sectionQuery.data?.items.length ?? 0;
    setCursor((prev) => (prev + 1 < total ? prev + 1 : 0));
  }, [sectionQuery.data]);

  const handlePrev = useCallback(() => {
    const total = sectionQuery.data?.items.length ?? 0;
    setCursor((prev) => (prev - 1 >= 0 ? prev - 1 : Math.max(0, total - 1)));
  }, [sectionQuery.data]);

  // ── Loading / error states ──────────────────────────────────────────────────

  if (sectionQuery.isPending) {
    return <LoadingState label="Loading backlog" />;
  }
  if (sectionQuery.isError) {
    if (sectionQuery.error instanceof NetworkError) {
      return <BackendUnavailable onRetry={() => void sectionQuery.refetch()} />;
    }
    return (
      <ErrorState
        description={
          sectionQuery.error instanceof ApiError
            ? sectionQuery.error.message
            : 'Could not load the backlog.'
        }
        onRetry={() => void sectionQuery.refetch()}
      />
    );
  }

  const items = sectionQuery.data?.items ?? [];

  if (items.length === 0) {
    return (
      <EmptyState
        title="No words in your backlog"
        description="Move a word to Backlog from the Review screen when you want to re-study it later."
      />
    );
  }

  return (
    <View data-testid="backlog-page">
      <Heading level={2}>Backlog</Heading>

      <SectionCard marginBottom="size-300">
        <Flex gap="size-100" alignItems="center" marginBottom="size-200">
          <Heading level={3} margin={0}>
            {currentItem?.word ?? currentItem?.slug}
          </Heading>
          <Text UNSAFE_style={{ color: 'var(--spectrum-global-color-gray-600)', fontSize: '0.9rem' }}>
            {cursor + 1} / {items.length}
          </Text>
        </Flex>

        {wordQuery.isPending ? (
          <LoadingState label="Loading word" />
        ) : wordQuery.isError ? (
          <ErrorState
            description="Could not load the word details."
            onRetry={() => void wordQuery.refetch()}
          />
        ) : wordQuery.data ? (
          <WordReveal word={wordQuery.data} />
        ) : null}

        <Flex gap="size-150" wrap marginTop="size-300">
          <Button
            variant="accent"
            style="fill"
            onPress={handleReturnToLearned}
            isDisabled={returnMutation.isPending || currentItem == null}
            data-testid="return-to-learned"
          >
            {returnMutation.isPending ? 'Returning…' : 'Return to Learned'}
          </Button>

          {items.length > 1 ? (
            <>
              <Button
                variant="secondary"
                onPress={handlePrev}
                isDisabled={returnMutation.isPending}
                data-testid="backlog-prev"
              >
                ← Previous
              </Button>
              <Button
                variant="secondary"
                onPress={handleNext}
                isDisabled={returnMutation.isPending}
                data-testid="backlog-next"
              >
                Next →
              </Button>
            </>
          ) : null}
        </Flex>

        {returnMutation.isError ? (
          <InlineAlert variant="negative" data-testid="backlog-error" marginTop="size-200">
            <Heading>Could not return word</Heading>
            <Content>The word is still in your backlog. Try again.</Content>
          </InlineAlert>
        ) : null}
      </SectionCard>
    </View>
  );
}
