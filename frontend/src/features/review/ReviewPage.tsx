import { useCallback, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Button, Flex, Heading, InlineAlert, Content, TextArea, View } from '@adobe/react-spectrum';
import { fetchWord } from '../../api/catalog';
import {
  fetchQueue,
  fetchSectionCounts,
  moveBacklog,
  skipReview,
  submitReview,
  type QueueItem,
  type ReviewSubmitResponse,
} from '../../api/study';
import { ApiError, NetworkError } from '../../api/client';
import { BackendUnavailable, EmptyState, ErrorState, LoadingState } from '../../components/states';
import { SectionCard } from '../../components/Card';
import { WordReveal } from '../study/WordReveal';
import { JudgeVerdictCard } from '../study/JudgeVerdictCard';
import { useAttemptKey } from '../study/useAttemptKey';

const DUE_REASONS = new Set(['learning', 'overdue', 'due_today']);

export function ReviewPage() {
  const queryClient = useQueryClient();
  const [understanding, setUnderstanding] = useState('');
  const [result, setResult] = useState<ReviewSubmitResponse | null>(null);

  const queueQuery = useQuery({
    queryKey: ['queue'],
    queryFn: ({ signal }) => fetchQueue(signal),
  });

  const countsQuery = useQuery({
    queryKey: ['sectionCounts'],
    queryFn: ({ signal }) => fetchSectionCounts(signal),
  });

  const nextDue: QueueItem | null = useMemo(
    () => queueQuery.data?.items.find((i) => DUE_REASONS.has(i.reason)) ?? null,
    [queueQuery.data],
  );

  // Blind recall: the word is only revealed after an understanding is submitted.
  const wordQuery = useQuery({
    queryKey: ['word', nextDue?.slug],
    queryFn: ({ signal }) => fetchWord(nextDue!.slug, signal),
    enabled: nextDue != null && result != null,
  });

  const { key: attemptKey, reset: resetAttemptKey } = useAttemptKey(
    nextDue ? `review:${nextDue.word_id}` : null,
  );

  const mutation = useMutation({
    mutationFn: () =>
      submitReview({
        word_id: nextDue!.word_id,
        understanding_text: understanding.trim(),
        idempotency_key: attemptKey!,
        mode: 'recall',
      }),
    onSuccess: (data) => {
      setResult(data);
      void queryClient.invalidateQueries({ queryKey: ['pileCounts'] });
    },
  });

  // Skip = "I don't know": no answer, lowest FSRS rating (Again). Works even
  // when the tutor/judge is offline because there is nothing to grade.
  const skipMutation = useMutation({
    mutationFn: () =>
      skipReview({
        word_id: nextDue!.word_id,
        idempotency_key: attemptKey!,
      }),
    onSuccess: (data) => {
      setResult(data);
      void queryClient.invalidateQueries({ queryKey: ['pileCounts'] });
    },
  });

  // Move to Backlog: send the word to Backlog so it leaves the review queue.
  const backlogMutation = useMutation({
    mutationFn: () =>
      moveBacklog({
        word_id: nextDue!.word_id,
        direction: 'to_backlog',
      }),
    onSuccess: () => {
      // The backend has already excluded this word from the queue; invalidate
      // so the next queue fetch reflects the removal.
      void queryClient.invalidateQueries({ queryKey: ['queue'] });
      void queryClient.invalidateQueries({ queryKey: ['pileCounts'] });
      void queryClient.invalidateQueries({ queryKey: ['section', 'backlog'] });
      // Reset local state so we're ready for the next word.
      resetAttemptKey();
      setResult(null);
      setUnderstanding('');
    },
  });

  const handleSubmit = useCallback(() => {
    if (mutation.isPending || skipMutation.isPending || backlogMutation.isPending) return;
    if (!attemptKey) return; // key not minted yet; avoid a keyless submit
    if (understanding.trim().length === 0) return; // require an answer
    mutation.mutate();
  }, [mutation, skipMutation.isPending, backlogMutation.isPending, attemptKey, understanding]);

  const handleSkip = useCallback(() => {
    if (mutation.isPending || skipMutation.isPending || backlogMutation.isPending) return;
    if (!attemptKey) return;
    skipMutation.mutate();
  }, [mutation.isPending, skipMutation, backlogMutation.isPending, attemptKey]);

  const handleMoveToBacklog = useCallback(() => {
    if (mutation.isPending || skipMutation.isPending || backlogMutation.isPending) return;
    if (!nextDue) return;
    backlogMutation.mutate();
  }, [mutation.isPending, skipMutation.isPending, backlogMutation, nextDue]);

  const handleNext = useCallback(() => {
    // Rotate the key so this word coming due again (e.g. relearning) is a fresh
    // review rather than a replay that would stall its schedule.
    resetAttemptKey();
    setResult(null);
    setUnderstanding('');
    void queryClient.invalidateQueries({ queryKey: ['queue'] });
  }, [resetAttemptKey, queryClient]);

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

      <Flex gap="size-300" marginBottom="size-200" data-testid="review-counts">
        <View>
          <Heading level={4} margin={0} data-testid="count-learned">
            {countsQuery.data?.learned ?? '—'}
          </Heading>
          <span style={{ color: 'var(--spectrum-global-color-gray-700)', fontSize: '0.85rem' }}>
            Learned
          </span>
        </View>
        <View>
          <Heading level={4} margin={0} data-testid="count-backlog">
            {countsQuery.data?.backlog ?? '—'}
          </Heading>
          <span style={{ color: 'var(--spectrum-global-color-gray-700)', fontSize: '0.85rem' }}>
            Review
          </span>
        </View>
      </Flex>

      <Flex direction="column" gap="size-300" maxWidth="size-8000">
      {!nextDue && result == null ? (
        <EmptyState
          title="Nothing due right now"
          description="You're all caught up. New words are available in the Learn tab."
        />
      ) : result != null ? (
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
              Continue
            </Button>
          </Flex>
        </Flex>
      ) : (
        <SectionCard data-testid="review-input-section">
          <Heading level={3}>{nextDue!.slug}</Heading>
          <Flex direction="column" gap="size-200">
          <TextArea
            label="What does this word mean?"
            description="Type your understanding. The tutor will grade it and correct any gaps."
            value={understanding}
            onChange={setUnderstanding}
            isRequired
            width="100%"
            data-testid="understanding-input"
          />
          <Flex gap="size-150" wrap>
            <Button
              variant="primary"
              style="fill"
              onPress={handleSubmit}
              isDisabled={
                understanding.trim().length === 0 ||
                mutation.isPending ||
                skipMutation.isPending ||
                backlogMutation.isPending
              }
              data-testid="submit-understanding"
            >
              {mutation.isPending ? 'Grading…' : 'Submit'}
            </Button>
            <Button
              variant="secondary"
              onPress={handleSkip}
              isDisabled={mutation.isPending || skipMutation.isPending || backlogMutation.isPending}
              data-testid="skip-review"
            >
              {skipMutation.isPending ? 'Skipping…' : "Skip — I don't know"}
            </Button>
            <Button
              variant="secondary"
              onPress={handleMoveToBacklog}
              isDisabled={mutation.isPending || skipMutation.isPending || backlogMutation.isPending}
              data-testid="move-to-backlog"
            >
              {backlogMutation.isPending ? 'Moving…' : 'Move to Backlog'}
            </Button>
          </Flex>
          {mutation.isError || skipMutation.isError ? (
            <InlineAlert variant="negative" data-testid="review-error">
              <Heading>Could not submit</Heading>
              <Content>
                This word is still due — your progress was not changed. Try submitting again.
              </Content>
            </InlineAlert>
          ) : null}
          {backlogMutation.isError ? (
            <InlineAlert variant="negative" data-testid="backlog-move-error">
              <Heading>Could not move to Backlog</Heading>
              <Content>This word is still in your review queue. Try again.</Content>
            </InlineAlert>
          ) : null}
          </Flex>
        </SectionCard>
      )}
      </Flex>
    </View>
  );
}
