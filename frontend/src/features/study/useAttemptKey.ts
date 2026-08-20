import { useCallback, useEffect, useState } from 'react';

export interface AttemptKey {
  /** Stable idempotency key for the current attempt, or null when inactive. */
  key: string | null;
  /**
   * Rotate to a fresh key for the current attempt id.
   *
   * Call this once a submission has *succeeded*, so the next attempt of the
   * same word (e.g. a relearning card that comes due again in the same tab)
   * gets a new key instead of replaying the just-recorded review.
   */
  reset: () => void;
}

/**
 * A stable idempotency key for a study attempt.
 *
 * The key is persisted in sessionStorage under the attempt id, so a page
 * reload mid-attempt reuses the same key: resubmitting the rating is then a
 * no-op on the backend (idempotent), which is how we "safely resume" an
 * interrupted attempt without double-counting a review.
 *
 * A key must dedupe the retries of a *single* submission, not permanently bind
 * a word to one review. After a rating succeeds, callers invoke `reset()` to
 * mint a fresh key, so the same word recurring later in the queue advances
 * normally instead of being treated as a duplicate.
 *
 * `key` is null while no attempt is active.
 */
export function useAttemptKey(attemptId: string | null): AttemptKey {
  const [key, setKey] = useState<string | null>(null);

  useEffect(() => {
    if (attemptId == null) {
      setKey(null);
      return;
    }
    const storageKey = `attempt-key:${attemptId}`;
    let existing = safeGet(storageKey);
    if (!existing) {
      existing = `${attemptId}:${generateId()}`;
      safeSet(storageKey, existing);
    }
    setKey(existing);
  }, [attemptId]);

  const reset = useCallback(() => {
    if (attemptId == null) return;
    const storageKey = `attempt-key:${attemptId}`;
    const fresh = `${attemptId}:${generateId()}`;
    safeSet(storageKey, fresh);
    setKey(fresh);
  }, [attemptId]);

  return { key, reset };
}

function generateId(): string {
  const cryptoObj = globalThis.crypto;
  if (cryptoObj && 'randomUUID' in cryptoObj) {
    return cryptoObj.randomUUID();
  }
  return `${Date.now()}-${Math.floor(Math.random() * 1e9)}`;
}

function safeGet(key: string): string | null {
  try {
    return window.sessionStorage.getItem(key);
  } catch {
    return null;
  }
}

function safeSet(key: string, value: string): void {
  try {
    window.sessionStorage.setItem(key, value);
  } catch {
    // Ignore storage failures (private mode, etc.); a fresh key is still safe
    // enough because the mutation itself guards against concurrent submits.
  }
}
