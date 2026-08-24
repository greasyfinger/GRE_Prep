import { apiRequest } from './client';
import type { components } from './schema';

export type LeaderboardSyncResult = components['schemas']['LeaderboardSyncResponse'];

/** Push the current score snapshot to the remote leaderboard (opt-in). */
export function syncScore(signal?: AbortSignal): Promise<LeaderboardSyncResult> {
  return apiRequest<LeaderboardSyncResult>('/leaderboard/sync', { method: 'POST', signal });
}

/**
 * The deployed leaderboard web page URL, or null when unset. When null the
 * frontend hides the leaderboard section entirely.
 */
export function leaderboardPageUrl(): string | null {
  const url = import.meta.env.VITE_LEADERBOARD_URL?.trim();
  return url ? url : null;
}
