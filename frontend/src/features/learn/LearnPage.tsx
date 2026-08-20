import { useCallback, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Button,
  Flex,
  Heading,
  TextField,
  View,
} from '@adobe/react-spectrum';
import { fetchWord } from '../../api/catalog';
import { fetchQueue, submitReview, type RatingValue } from '../../api/study';
import { ApiError, NetworkError } from '../../api/client';
import { BackendUnavailable, EmptyState, ErrorState, LoadingState } from '../../components/states';
import { RatingControls } from '../study/RatingControls';
import { WordReveal } from '../study/WordReveal';
import { useAttemptKey } from '../study/useAttemptKey';

export function LearnPage() {
  const queryClient = useQueryClient();
  const [revealed, setRevealed] = useState(false);
  const [recall, setRecall] = useState('');

  const queueQuery = useQuery({
    queryKey: ['queue'],
    queryFn: ({ signal }) => fetchQueue(signal),
  });

  const nextNew = useMemo(
    () => queueQuery.data?.items.find((i) => i.reason === 'new') ?? null,
    [queueQuery.data],
  );

  const wordQuery = useQuery({
    queryKey: ['word', nextNew?.slug],
    queryFn: ({ signal }) => fetchWord(nextNew!.slug, signal),
    enabled: nextNew != null && revealed,
  });

  // A stable idempotency key per (word) attempt, persisted so a reload during
  // an in-flight rating cannot cause a double submission.
  const { key: attemptKey, reset: resetAttemptKey } = useAttemptKey(
    nextNew ? `learn:${nextNew.word_id}` : null,
  );

  const mutation = useMutation({
    mutationFn: (rating: RatingValue) =>
      submitReview({
        word_id: nextNew!.word_id,
        rating,
        idempotency_key: attemptKey!,
        mode: 'learn',
      }),
    onSuccess: () => {
      // The rating landed: rotate the key so a later attempt of the same word
      // is a fresh review, not an idempotent replay of this one.
      resetAttemptKey();
      // Move to the next word: reset local state and refetch the queue.
      setRevealed(false);
      setRecall('');
      void queryClient.invalidateQueries({ queryKey: ['queue'] });
      void queryClient.invalidateQueries({ queryKey: ['pileCounts'] });
    },
  });

  const handleRate = useCallback(
    (rating: RatingValue) => {
      if (mutation.isPending) return; // guard double submission
      if (!attemptKey) return; // key not minted yet; avoid a keyless submit
      mutation.mutate(rating);
    },
    [mutation, attemptKey],
  );

  if (queueQuery.isPending) {
    return <LoadingState label="Loading learn session" />;
  }
  if (queueQuery.isError) {
    if (queueQuery.error instanceof NetworkError) {
      return <BackendUnavailable onRetry={() => void queueQuery.refetch()} />;
    }
    return (
      <ErrorState
        description={
          queueQuery.error instanceof ApiError
            ? queueQuery.error.message
            : 'Could not load the queue.'
        }
        onRetry={() => void queueQuery.refetch()}
      />
    );
  }

  if (!nextNew) {
    return (
      <EmptyState
        title="No new words today"
        description="You've started every available word. Check the Review tab for due items."
      />
    );
  }

  return (
    <View data-testid="learn-page">
      <Heading level={2}>Learn a new word</Heading>
      {!revealed ? (
        <Flex direction="column" gap="size-200" maxWidth="size-4600">
          <Heading level={3}>{nextNew.slug}</Heading>
          <TextField
            label="What do you think it means? (optional)"
            value={recall}
            onChange={setRecall}
            data-testid="recall-input"
          />
          <Flex>
            <Button
              variant="accent"
              onPress={() => setRevealed(true)}
              data-testid="reveal-button"
            >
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
            <ErrorState
              title="Could not save your rating"
              description="Your progress was not changed. Try again."
              onRetry={() => {}}
            />
          ) : null}
        </Flex>
      )}
    </View>
  );
}
