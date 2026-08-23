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
export type BacklogMoveRequest = components['schemas']['BacklogMoveRequest'];
export type BacklogMoveResponse = components['schemas']['BacklogMoveResponse'];
export type SectionCounts = components['schemas']['SectionCountsOut'];
export type SectionList = components['schemas']['SectionListOut'];
export type SectionName = 'to_learn' | 'learned' | 'backlog';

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

/**
 * Move a word into or out of the Backlog section.
 * direction: 'to_backlog' (Learned → Backlog) or 'to_learned' (Backlog → Learned).
 */
export function moveBacklog(body: BacklogMoveRequest): Promise<BacklogMoveResponse> {
  return apiRequest<BacklogMoveResponse>('/study/backlog', { method: 'POST', body });
}

/** Fetch counts for all three sections (to_learn, learned, backlog). */
export function fetchSectionCounts(signal?: AbortSignal): Promise<SectionCounts> {
  return apiRequest<SectionCounts>('/study/sections', { signal });
}

/** Fetch a paginated word list for a single section. */
export function fetchSection(
  section: SectionName,
  params: { limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<SectionList> {
  const query = new URLSearchParams();
  if (params.limit != null) query.set('limit', String(params.limit));
  if (params.offset != null) query.set('offset', String(params.offset));
  const suffix = query.toString() ? `?${query.toString()}` : '';
  return apiRequest<SectionList>(`/study/sections/${section}${suffix}`, { signal });
}

export type IntuitionCheckRequest = components['schemas']['IntuitionCheckRequest'];
export type IntuitionCheckResponse = components['schemas']['IntuitionCheckResponse'];
export type MarkLearnedRequest = components['schemas']['MarkLearnedRequest'];
export type MarkLearnedResponse = components['schemas']['MarkLearnedResponse'];

/**
 * Non-grading intuition check during the Learn flow.
 * Compares the learner's guess against the word's definition and returns
 * "close" / "not close" + a short note.  Never grades or modifies any
 * scheduler state.  When the judge is unavailable, available == false —
 * the Learn flow must continue regardless.
 */
export function intuitionCheck(body: IntuitionCheckRequest): Promise<IntuitionCheckResponse> {
  return apiRequest<IntuitionCheckResponse>('/study/intuition', { method: 'POST', body });
}

/**
 * Mark a To-Learn word as Learned: introduces it into the FSRS schedule with
 * a neutral Rating.good (not a recall grade).  Idempotent — replaying the
 * same idempotency_key is safe.
 */
export function markLearned(body: MarkLearnedRequest): Promise<MarkLearnedResponse> {
  return apiRequest<MarkLearnedResponse>('/study/mark-learned', { method: 'POST', body });
}
