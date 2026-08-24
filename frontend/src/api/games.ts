import { apiRequest } from './client';
import type { components } from './schema';

// ── Re-exported schema types ─────────────────────────────────────────────────

export type GameGroupOption = components['schemas']['GameGroupOption'];
export type GameOptionsOut = components['schemas']['GameOptionsOut'];
export type QuizQuestionOut = components['schemas']['QuizQuestionOut'];
export type QuizRoundOut = components['schemas']['QuizRoundOut'];
export type MatchingPairOut = components['schemas']['MatchingPairOut'];
export type MatchingRoundOut = components['schemas']['MatchingRoundOut'];

/** Allowed values for the `type` filter across all game endpoints. */
export type GameType = 'definition' | 'synonym' | 'both';

// ── API helpers ──────────────────────────────────────────────────────────────

/**
 * Return per-group eligible learned-word counts for the given type.
 * Used to populate the group selector on the Practice setup page.
 */
export function fetchGameOptions(
  type: GameType,
  signal?: AbortSignal,
): Promise<GameOptionsOut> {
  return apiRequest<GameOptionsOut>(`/study/games/options?type=${encodeURIComponent(type)}`, {
    signal,
  });
}

export interface FetchQuizParams {
  type: GameType;
  groups?: number[];
  count?: number;
  seed?: number;
}

/**
 * Build a deterministic multiple-choice quiz round.
 * `groups` is joined as a comma-separated list; omit or pass empty for all eligible.
 */
export function fetchQuiz(
  { type, groups, count, seed }: FetchQuizParams,
  signal?: AbortSignal,
): Promise<QuizRoundOut> {
  const q = new URLSearchParams();
  q.set('type', type);
  if (groups && groups.length > 0) q.set('groups', groups.join(','));
  if (count != null) q.set('count', String(count));
  if (seed != null) q.set('seed', String(seed));
  return apiRequest<QuizRoundOut>(`/study/games/quiz?${q.toString()}`, { signal });
}

export interface FetchMatchingParams {
  type: GameType;
  groups?: number[];
  size?: number;
  seed?: number;
}

/**
 * Build a deterministic matching game round.
 * `groups` is joined as a comma-separated list; omit or pass empty for all eligible.
 */
export function fetchMatching(
  { type, groups, size, seed }: FetchMatchingParams,
  signal?: AbortSignal,
): Promise<MatchingRoundOut> {
  const q = new URLSearchParams();
  q.set('type', type);
  if (groups && groups.length > 0) q.set('groups', groups.join(','));
  if (size != null) q.set('size', String(size));
  if (seed != null) q.set('seed', String(seed));
  return apiRequest<MatchingRoundOut>(`/study/games/matching?${q.toString()}`, { signal });
}
