import { apiRequest } from './client';
import type { components } from './schema';

export type Queue = components['schemas']['QueueOut'];
export type QueueItem = components['schemas']['QueueItemOut'];
export type Reveal = components['schemas']['RevealOut'];
export type ReviewSubmitRequest = components['schemas']['ReviewSubmitRequest'];
export type ReviewSubmitResponse = components['schemas']['ReviewSubmitResponse'];
export type Session = components['schemas']['SessionOut'];

export type RatingValue = 1 | 2 | 3 | 4;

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
