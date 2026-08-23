import { apiRequest } from './client';
import type { components } from './schema';

export type Queue = components['schemas']['QueueOut'];
export type QueueItem = components['schemas']['QueueItemOut'];
export type Reveal = components['schemas']['RevealOut'];
export type ReviewSubmitRequest = components['schemas']['ReviewSubmitRequest'];
export type ReviewSubmitResponse = components['schemas']['ReviewSubmitResponse'];
export type ReviewSkipRequest = components['schemas']['ReviewSkipRequest'];
export type ManualMoveRequest = components['schemas']['ManualMoveRequest'];
export type Session = components['schemas']['SessionOut'];

export function fetchQueue(signal?: AbortSignal): Promise<Queue> {
  return apiRequest<Queue>('/study/queue', { signal });
}

export function fetchReveal(slug: string, signal?: AbortSignal): Promise<Reveal> {
  return apiRequest<Reveal>(`/study/reveal/${encodeURIComponent(slug)}`, { signal });
}

export function createSession(kind: 'learn' | 'review'): Promise<Session> {
  return apiRequest<Session>('/study/sessions', { method: 'POST', body: { kind } });
}

export function submitReview(body: ReviewSubmitRequest): Promise<ReviewSubmitResponse> {
  return apiRequest<ReviewSubmitResponse>('/study/reviews', { method: 'POST', body });
}

/** Submit no answer during review: the lowest FSRS rating, works offline. */
export function skipReview(body: ReviewSkipRequest): Promise<ReviewSubmitResponse> {
  return apiRequest<ReviewSubmitResponse>('/study/skip', { method: 'POST', body });
}

/**
 * Manually move a word's pile through FSRS: `promote` (Revision -> Done, Good)
 * or `demote` (Done -> Revision, Again). Only valid for an introduced word.
 */
export function manualMove(body: ManualMoveRequest): Promise<ReviewSubmitResponse> {
  return apiRequest<ReviewSubmitResponse>('/study/moves', { method: 'POST', body });
}
