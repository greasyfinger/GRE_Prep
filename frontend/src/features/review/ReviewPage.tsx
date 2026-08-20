import { useCallback, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Button, Flex, Heading, InlineAlert, Content, Text, View } from '@adobe/react-spectrum';
import { fetchWord } from '../../api/catalog';
import {
  fetchQueue,
  submitReview,
  type QueueItem,
  type RatingValue,
  type ReviewSubmitResponse,
} from '../../api/study';
import { ApiError, NetworkError } from '../../api/client';
import { BackendUnavailable, EmptyState, ErrorState, LoadingState } from '../../components/states';
import { RatingControls } from '../study/RatingControls';
import { WordReveal } from '../study/WordReveal';
import { useAttemptKey } from '../study/useAttemptKey';

const DUE_REASONS = new Set(['learning', 'overdue', 'due_today']);

export function ReviewPage() {
  const queryClient = useQueryClient();
  const [revealed, setRevealed] = useState(false);
  const [lastResult, setLastResult] = useState<ReviewSubmitResponse | null>(null);

  const queueQuery = useQuery({
    queryKey: ['queue'],
    queryFn: ({ signal }) => fetchQueue(signal),
  });

  const nextDue: QueueItem | null = useMemo(
    () => queueQuery.data?.items.find((i) => DUE_REASONS.has(i.reason)) ?? null,
    [queueQuery.data],
  );

  const wordQuery = useQuery({
    queryKey: ['word', nextDue?.slug],
    queryFn: ({ signal }) => fetchWord(nextDue!.slug, signal),
    enabled: nextDue != null && revealed,
  });

  const { key: attemptKey, reset: resetAttemptKey } = useAttemptKey(
    nextDue ? `review:${nextDue.word_id}` : null,
  );

  const mutation = useMutation({
    mutationFn: (rating: RatingValue) =>
      submitReview({
        word_id: nextDue!.word_id,
        rating,
        idempotency_key: attemptKey!,
        mode: 'recall',
      }),
    onSuccess: (result) => {
      // Rotate the key so this word coming due again (e.g. relearning) is a
      // fresh review rather than a replay that would stall its schedule.
      resetAttemptKey();
      setLastResult(result);
      setRevealed(false);
      void queryClient.invalidateQueries({ queryKey: ['queue'] });
      void queryClient.invalidateQueries({ queryKey: ['pileCounts'] });
    },
  });

  const handleRate = useCallback(
    (rating: RatingValue) => {
      if (mutation.isPending) return;
      if (!attemptKey) return; // key not minted yet; avoid a keyless submit
      mutation.mutate(rating);
    },
    [mutation, attemptKey],
  );

  if (queueQuery.isPending) {
    return <LoadingState label="Loading review session" />;
  }
  if (queueQuery.isError) {
    if (queueQuery.error instanceof NetworkError) {
      return <BackendUnavailable onRetry={() => void queueQuery.refetch()} />;
    }
    return (
      <ErrorState
        description={
          queueQuery.error instanceof ApiError ? queueQuery.error.message : 'Could not load reviews.'
        }
        onRetry={() => void queueQuery.refetch()}
      />
    );
  }

  return (
    <View data-testid="review-page">
      <Heading level={2}>Review</Heading>

      {lastResult ? <ResultFeedback result={lastResult} /> : null}

      {!nextDue ? (
        <EmptyState
          title="Nothing due right now"
          description="You're all caught up. New words are available in the Learn tab."
        />
      ) : !revealed ? (
        <Flex direction="column" gap="size-200" maxWidth="size-4600">
          <Heading level={3}>{nextDue.slug}</Heading>
          <Text>Try to recall the meaning, then reveal to check.</Text>
          <Flex>
            <Button variant="accent" onPress={() => setRevealed(true)} data-testid="reveal-button">
              Reveal
            </Button>
          </Flex>
        </Flex>
      ) : (
        <Flex direction="column" gap="size-300">
          {wordQuery.isPending ? (
            <LoadingState label="Revealing word" />
          ) : wordQuery.isError ? (
            <ErrorState
              description="Could not load the word."
              onRetry={() => void wordQuery.refetch()}
            />
          ) : (
            <WordReveal word={wordQuery.data} />
          )}
          <View>
            <Heading level={3}>How well did you recall it?</Heading>
            <RatingControls onRate={handleRate} isSubmitting={mutation.isPending} />
          </View>
          {mutation.isError ? (
            <InlineAlert variant="negative" data-testid="review-error">
              <Heading>Could not save your rating</Heading>
              <Content>
                This word is still due — your progress was not changed. Try rating it again.
              </Content>
            </InlineAlert>
          ) : null}
        </Flex>
      )}
    </View>
  );
}

function ResultFeedback({ result }: { result: ReviewSubmitResponse }) {
  const relearning = result.scheduler_state.state === 'relearning';
  const isCorrect = result.event.is_correct;
  return (
    <View marginBottom="size-300">
      <InlineAlert
        variant={isCorrect ? 'positive' : 'notice'}
        data-testid="result-feedback"
        data-state={result.scheduler_state.state}
      >
        <Heading>{isCorrect ? 'Correct' : 'Marked for relearning'}</Heading>
        <Content>
          {relearning
            ? 'This word entered relearning and will come back soon.'
            : `Next review scheduled. Current state: ${result.scheduler_state.state}.`}
        </Content>
      </InlineAlert>
    </View>
  );
}
