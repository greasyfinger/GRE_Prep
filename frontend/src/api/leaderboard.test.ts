import { afterEach, describe, expect, it, vi } from 'vitest';
import { leaderboardPageUrl, syncScore } from './leaderboard';

afterEach(() => {
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
});

describe('leaderboard api client', () => {
  it('syncScore POSTs to /leaderboard/sync and returns the result', async () => {
    const fetchMock = vi.fn(
      async (_url: RequestInfo | URL, _init?: RequestInit) =>
        new Response(JSON.stringify({ ok: true, detail: 'Score synced.' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
    );
    vi.stubGlobal('fetch', fetchMock);

    const result = await syncScore();
    expect(result).toEqual({ ok: true, detail: 'Score synced.' });
    const call = fetchMock.mock.calls[0]!;
    expect(String(call[0])).toContain('/leaderboard/sync');
    expect(call[1]?.method).toBe('POST');
  });

  it('leaderboardPageUrl returns the env url when set', () => {
    vi.stubEnv('VITE_LEADERBOARD_URL', 'https://gre-leaderboard.onrender.com/');
    expect(leaderboardPageUrl()).toBe('https://gre-leaderboard.onrender.com/');
  });

  it('leaderboardPageUrl returns null when unset', () => {
    vi.stubEnv('VITE_LEADERBOARD_URL', '');
    expect(leaderboardPageUrl()).toBeNull();
  });
});
