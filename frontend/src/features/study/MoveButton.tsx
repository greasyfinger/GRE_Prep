import { useCallback } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Button, InlineAlert, Content, Heading, Flex } from '@adobe/react-spectrum';
import { manualMove } from '../../api/study';

/**
 * A learner-initiated pile move applied through FSRS.
 *
 * - `promote` (Revision -> Done): "Mark as learned" — applies a Good rating.
 * - `demote` (Done -> Revision): "Move out of learned" — applies an Again
 *   rating so the word comes back into rotation.
 *
 * The backend rejects a move on a never-introduced word (there is no recall to
 * grade), so this button is only meaningful for words already in Revision/Done.
 * A fresh idempotency key is minted per press so repeated moves each advance the
 * schedule (they are distinct recall assertions, not retries of one submission).
 */
export function MoveButton({
  wordId,
  direction,
  onMoved,
}: {
  wordId: number;
  direction: 'promote' | 'demote';
  onMoved?: () => void;
}) {
  const queryClient = useQueryClient();

  const mutation = useMutation({
    mutationFn: () =>
      manualMove({
        word_id: wordId,
        direction,
        idempotency_key: `move:${direction}:${wordId}:${crypto.randomUUID()}`,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['pileCounts'] });
      void queryClient.invalidateQueries({ queryKey: ['pile'] });
      void queryClient.invalidateQueries({ queryKey: ['queue'] });
      onMoved?.();
    },
  });

  const onPress = useCallback(() => {
    if (mutation.isPending) return;
    mutation.mutate();
  }, [mutation]);

  const label = direction === 'promote' ? 'Mark as learned' : 'Move out of learned';
  const pendingLabel = direction === 'promote' ? 'Marking…' : 'Moving…';

  return (
    <Flex direction="column" gap="size-100">
      <Button
        variant={direction === 'promote' ? 'accent' : 'secondary'}
        onPress={onPress}
        isDisabled={mutation.isPending}
        data-testid={`move-${direction}`}
      >
        {mutation.isPending ? pendingLabel : label}
      </Button>
      {mutation.isError ? (
        <InlineAlert variant="negative" data-testid={`move-${direction}-error`}>
          <Heading>Could not move</Heading>
          <Content>The word's schedule was not changed. Try again.</Content>
        </InlineAlert>
      ) : null}
    </Flex>
  );
}
