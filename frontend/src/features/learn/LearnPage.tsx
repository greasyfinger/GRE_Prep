/**
 * LearnPage — reveal-first Learn flow.
 *
 * Flow per word:
 *   1. Show the word (slug). "Show" button reveals definition/etymology/
 *      relations via WordReveal (fetched from catalog).
 *   2. OPTIONAL non-grading intuition check: learner types a guess → calls
 *      POST /study/intuition → displays "close / not close" note.
 *      Clearly NOT a grade; completely skippable.
 *   3. "Mark as learned" → POST /study/mark-learned → advances to next new
 *      word (invalidates ['queue'] query + resets local state).
 *   4. TutorPanel embedded throughout so the learner can ask for explanations,
 *      etymology, examples, mnemonics, etc., grounded in the word.
 */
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
import {
  fetchQueue,
  intuitionCheck,
  markLearned,
  type IntuitionCheckResponse,
} from '../../api/study';
import { ApiError, NetworkError } from '../../api/client';
import { BackendUnavailable, EmptyState, ErrorState, LoadingState } from '../../components/states';
import { WordReveal } from '../study/WordReveal';
import { TutorPanel } from '../tutor/TutorPanel';
import { useAttemptKey } from '../study/useAttemptKey';

export function LearnPage() {
  const queryClient = useQueryClient();

  // Phase state: false → "prompt" (word shown, definition hidden); true → revealed
  const [revealed, setRevealed] = useState(false);

  // Optional intuition check
  const [guess, setGuess] = useState('');
  const [intuitionSubmitted, setIntuitionSubmitted] = useState(false);

  // --- Queue ---
  const queueQuery = useQuery({
    queryKey: ['queue'],
    queryFn: ({ signal }) => fetchQueue(signal),
  });

  const nextNew = useMemo(
    () => queueQuery.data?.items.find((i) => i.reason === 'new') ?? null,
    [queueQuery.data],
  );

  // --- Word details (only fetch after reveal) ---
  const wordQuery = useQuery({
    queryKey: ['word', nextNew?.slug],
    queryFn: ({ signal }) => fetchWord(nextNew!.slug, signal),
    enabled: nextNew != null && revealed,
  });

  // --- Idempotency key for mark-learned (stable per word) ---
  const { key: attemptKey, reset: resetAttemptKey } = useAttemptKey(
    nextNew ? `learn:${nextNew.word_id}` : null,
  );

  // --- Intuition check mutation (NON-grading) ---
  const intuitionMutation = useMutation<IntuitionCheckResponse, Error>({
    mutationFn: () =>
      intuitionCheck({
        word_id: nextNew!.word_id,
        guess_text: guess.trim(),
      }),
    onSuccess: () => {
      setIntuitionSubmitted(true);
    },
  });

  // --- Mark-as-learned mutation ---
  const markLearnedMutation = useMutation({
    mutationFn: () =>
      markLearned({
        word_id: nextNew!.word_id,
        idempotency_key: attemptKey!,
      }),
    onSuccess: () => {
      // Advance to the next new word: reset all local state, re-fetch queue
      resetAttemptKey();
      setRevealed(false);
      setGuess('');
      setIntuitionSubmitted(false);
      intuitionMutation.reset();
      void queryClient.invalidateQueries({ queryKey: ['queue'] });
      void queryClient.invalidateQueries({ queryKey: ['pileCounts'] });
    },
  });

  const handleShow = useCallback(() => {
    setRevealed(true);
  }, []);

  const handleIntuitionSubmit = useCallback(() => {
    if (intuitionMutation.isPending) return;
    if (guess.trim().length === 0) return;
    intuitionMutation.mutate();
  }, [intuitionMutation, guess]);

  const handleMarkLearned = useCallback(() => {
    if (markLearnedMutation.isPending) return;
    if (!attemptKey) return;
    markLearnedMutation.mutate();
  }, [markLearnedMutation, attemptKey]);

  // --- Loading / error guards ---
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

  const intuitionData = intuitionMutation.data ?? null;

  return (
    <View data-testid="learn-page">
      <Heading level={2}>Learn a new word</Heading>

      <Flex direction="column" gap="size-300" maxWidth="size-6000">
        {/* Word heading — always visible */}
        <Heading level={3} data-testid="learn-word-slug">
          {nextNew.slug}
        </Heading>

        {/* OPTIONAL intuition check — NON-grading, skippable, only before reveal */}
        {!revealed && (
          <View
            borderWidth="thin"
            borderColor="light"
            borderRadius="medium"
            padding="size-200"
            data-testid="intuition-section"
          >
            <Heading level={4}>Intuition check (optional — not graded)</Heading>
            <Content>
              Take a guess at this word&apos;s meaning before seeing the definition. This is just
              for you — it will never affect your score or schedule.
            </Content>
            <Flex direction="column" gap="size-150" marginTop="size-150">
              <TextArea
                label="What do you think this word means?"
                description="Optional: type a guess. Skip this and press Show whenever you're ready."
                value={guess}
                onChange={setGuess}
                data-testid="intuition-input"
                width="100%"
              />
              {!intuitionSubmitted && (
                <Button
                  variant="secondary"
                  onPress={handleIntuitionSubmit}
                  isDisabled={guess.trim().length === 0 || intuitionMutation.isPending}
                  data-testid="submit-intuition"
                >
                  {intuitionMutation.isPending ? 'Checking\u2026' : 'Check my guess'}
                </Button>
              )}

              {/* Intuition result — clearly labeled NOT a grade */}
              {intuitionMutation.isSuccess && intuitionData !== null && (
                <InlineAlert
                  variant={
                    !intuitionData.available
                      ? 'info'
                      : intuitionData.close
                        ? 'positive'
                        : 'notice'
                  }
                  data-testid="intuition-result"
                >
                  <Heading>
                    {!intuitionData.available
                      ? 'Intuition check unavailable'
                      : intuitionData.close
                        ? '\u2713 Close \u2014 good intuition!'
                        : '\u2717 Not quite \u2014 that\u2019s fine, now reveal the definition'}
                  </Heading>
                  <Content>
                    <em>This is not a grade and does not affect your schedule.</em>
                    {intuitionData.note ? ` ${intuitionData.note}` : ''}
                  </Content>
                </InlineAlert>
              )}
              {intuitionMutation.isError && (
                <InlineAlert variant="notice" data-testid="intuition-error">
                  <Heading>Intuition check failed</Heading>
                  <Content>Could not reach the server. You can still reveal and continue.</Content>
                </InlineAlert>
              )}
            </Flex>
          </View>
        )}

        {/* Show button — primary CTA, always available before reveal */}
        {!revealed && (
          <Flex>
            <Button
              variant="primary"
              style="fill"
              onPress={handleShow}
              data-testid="show-word"
            >
              Show definition &amp; details
            </Button>
          </Flex>
        )}

        {/* Revealed: WordReveal + Mark-as-learned button */}
        {revealed && (
          <Flex direction="column" gap="size-300">
            {wordQuery.isPending ? (
              <LoadingState label="Loading word details" />
            ) : wordQuery.isError ? (
              <ErrorState
                description="Could not load the word."
                onRetry={() => void wordQuery.refetch()}
              />
            ) : wordQuery.data ? (
              <WordReveal word={wordQuery.data} />
            ) : null}

            {markLearnedMutation.isError && (
              <InlineAlert variant="negative" data-testid="mark-learned-error">
                <Heading>Could not mark as learned</Heading>
                <Content>Your progress was not changed. Try again.</Content>
              </InlineAlert>
            )}

            <Flex>
              <Button
                variant="accent"
                style="fill"
                onPress={handleMarkLearned}
                isDisabled={markLearnedMutation.isPending || !attemptKey}
                data-testid="mark-learned"
              >
                {markLearnedMutation.isPending ? 'Saving\u2026' : 'Mark as learned'}
              </Button>
            </Flex>
          </Flex>
        )}

        {/* Embedded tutor panel — always visible, grounded in the current word */}
        <TutorPanel slug={nextNew.slug} />
      </Flex>
    </View>
  );
}
