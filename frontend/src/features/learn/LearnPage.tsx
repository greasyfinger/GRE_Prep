import { useCallback, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Button,
  Content,
  Flex,
  Heading,
  InlineAlert,
  TextArea,
  View,
} from '@adobe/react-spectrum';
import { fetchWord } from '../../api/catalog';
import { fetchQueue, submitReview, type ReviewSubmitResponse } from '../../api/study';
import { ApiError, NetworkError } from '../../api/client';
import { BackendUnavailable, EmptyState, ErrorState, LoadingState } from '../../components/states';
import { WordReveal } from '../study/WordReveal';
import { JudgeVerdictCard } from '../study/JudgeVerdictCard';
import { useAttemptKey } from '../study/useAttemptKey';

export function LearnPage() {
  const queryClient = useQueryClient();
  const [understanding, setUnderstanding] = useState('');
  const [result, setResult] = useState<ReviewSubmitResponse | null>(null);

  const queueQuery = useQuery({
    queryKey: ['queue'],
    queryFn: ({ signal }) => fetchQueue(signal),
  });

  const nextNew = useMemo(
    () => queueQuery.data?.items.find((i) => i.reason === 'new') ?? null,
    [queueQuery.data],
  );

  // The word is only revealed once an understanding has been submitted (blind
  // recall): the learner must commit to an answer before seeing the definition.
  const wordQuery = useQuery({
    queryKey: ['word', nextNew?.slug],
    queryFn: ({ signal }) => fetchWord(nextNew!.slug, signal),
    enabled: nextNew != null && result != null,
  });

  // A stable idempotency key per (word) attempt, persisted so a reload during
  // an in-flight submission cannot cause a double submission.
  const { key: attemptKey, reset: resetAttemptKey } = useAttemptKey(
    nextNew ? `learn:${nextNew.word_id}` : null,
  );

  const mutation = useMutation({
    mutationFn: () =>
      submitReview({
        word_id: nextNew!.word_id,
        understanding_text: understanding.trim(),
        idempotency_key: attemptKey!,
        mode: 'learn',
      }),
    onSuccess: (data) => {
      setResult(data);
      void queryClient.invalidateQueries({ queryKey: ['pileCounts'] });
    },
  });

  const handleSubmit = useCallback(() => {
    if (mutation.isPending) return; // guard double submission
    if (!attemptKey) return; // key not minted yet
    if (understanding.trim().length === 0) return; // require an answer
    mutation.mutate();
  }, [mutation, attemptKey, understanding]);

  const handleNext = useCallback(() => {
    // Move to the next word: rotate the key, clear local state, refetch queue.
    resetAttemptKey();
    setResult(null);
    setUnderstanding('');
    void queryClient.invalidateQueries({ queryKey: ['queue'] });
  }, [resetAttemptKey, queryClient]);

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
      {result == null ? (
        <Flex direction="column" gap="size-200" maxWidth="size-4600">
          <Heading level={3}>{nextNew.slug}</Heading>
          <TextArea
            label="What do you think this word means?"
            description="Type your understanding. The tutor will grade it and correct any gaps."
            value={understanding}
            onChange={setUnderstanding}
            isRequired
            data-testid="understanding-input"
          />
          <Flex>
            <Button
              variant="primary"
              style="fill"
              onPress={handleSubmit}
              isDisabled={understanding.trim().length === 0 || mutation.isPending}
              data-testid="submit-understanding"
            >
              {mutation.isPending ? 'Grading…' : 'Submit'}
            </Button>
          </Flex>
          {mutation.isError ? (
            <InlineAlert variant="negative" data-testid="learn-error">
              <Heading>Could not submit</Heading>
              <Content>Your progress was not changed. Try submitting again.</Content>
            </InlineAlert>
          ) : null}
        </Flex>
      ) : (
        <Flex direction="column" gap="size-300">
          {result.graded && result.verdict ? (
            <JudgeVerdictCard verdict={result.verdict} />
          ) : (
            <InlineAlert variant="info" data-testid="ungraded-notice">
              <Heading>Saved — needs grading later</Heading>
              <Content>
                The tutor model was unavailable, so this attempt was recorded but not
                graded and your schedule was not changed.
              </Content>
            </InlineAlert>
          )}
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
          <Flex>
            <Button variant="primary" style="fill" onPress={handleNext} data-testid="next-word">
              Next word
            </Button>
          </Flex>
        </Flex>
      )}
    </View>
  );
}
