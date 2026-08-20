import { useEffect, useState } from 'react';

/**
 * A stable idempotency key for a study attempt.
 *
 * The key is persisted in sessionStorage under the attempt id, so a page
 * reload mid-attempt reuses the same key: resubmitting the rating is then a
 * no-op on the backend (idempotent), which is how we "safely resume" an
 * interrupted session without double-counting a review.
 *
 * Returns null while no attempt is active.
 */
export function useAttemptKey(attemptId: string | null): string | null {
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

  return key;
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
