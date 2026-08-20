import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import { useAttemptKey } from './useAttemptKey';

describe('useAttemptKey', () => {
  beforeEach(() => {
    window.sessionStorage.clear();
  });
  afterEach(() => {
    window.sessionStorage.clear();
  });

  it('returns a stable key across re-renders for the same attempt (reload safety)', () => {
    const { result, rerender } = renderHook(({ id }) => useAttemptKey(id), {
      initialProps: { id: 'learn:1' as string | null },
    });
    const first = result.current.key;
    expect(first).toBeTruthy();
    rerender({ id: 'learn:1' });
    expect(result.current.key).toBe(first);
  });

  it('persists the same key when a fresh hook mounts for the same attempt (reload mid-attempt)', () => {
    const a = renderHook(() => useAttemptKey('review:5'));
    const key1 = a.result.current.key;
    a.unmount();
    // A remount (e.g. after a page reload) reuses the persisted key so an
    // in-flight submission is not double-counted.
    const b = renderHook(() => useAttemptKey('review:5'));
    expect(b.result.current.key).toBe(key1);
  });

  it('rotates to a fresh key after reset() so a recurring word advances again', () => {
    const { result } = renderHook(() => useAttemptKey('review:7'));
    const before = result.current.key;
    expect(before).toBeTruthy();

    act(() => {
      result.current.reset();
    });

    const after = result.current.key;
    expect(after).toBeTruthy();
    // A new attempt for the same word must NOT reuse the submitted key,
    // otherwise the backend replays the old event and the schedule stalls.
    expect(after).not.toBe(before);
  });

  it('returns null and does nothing on reset when there is no active attempt', () => {
    const { result } = renderHook(() => useAttemptKey(null));
    expect(result.current.key).toBeNull();
    act(() => {
      result.current.reset();
    });
    expect(result.current.key).toBeNull();
  });
});
