/**
 * Again / Hard / Good / Easy rating controls.
 *
 * Keyboard: 1=Again, 2=Hard, 3=Good, 4=Easy while the controls are active.
 * The buttons are disabled while a submission is in flight to prevent double
 * submission.
 */
import { useEffect } from 'react';
import { Button, Flex } from '@adobe/react-spectrum';
import type { RatingValue } from '../../api/study';

const RATINGS: { value: RatingValue; label: string; key: string }[] = [
  { value: 1, label: 'Again', key: '1' },
  { value: 2, label: 'Hard', key: '2' },
  { value: 3, label: 'Good', key: '3' },
  { value: 4, label: 'Easy', key: '4' },
];

export function RatingControls({
  onRate,
  isSubmitting,
}: {
  onRate: (rating: RatingValue) => void;
  isSubmitting: boolean;
}) {
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (isSubmitting) return;
      const match = RATINGS.find((r) => r.key === e.key);
      if (match) {
        e.preventDefault();
        onRate(match.value);
      }
    }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onRate, isSubmitting]);

  return (
    <div role="group" aria-label="Rate your recall">
      <Flex gap="size-150" wrap>
        {RATINGS.map((r) => (
          <Button
            key={r.value}
            variant={r.value === 1 ? 'negative' : r.value === 4 ? 'accent' : 'primary'}
            onPress={() => onRate(r.value)}
            isDisabled={isSubmitting}
            aria-keyshortcuts={r.key}
          >
            {r.label} ({r.key})
          </Button>
        ))}
      </Flex>
    </div>
  );
}
