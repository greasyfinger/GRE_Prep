import { apiRequest } from './client';
import type { components } from './schema';

export type PileCounts = components['schemas']['PileCountsOut'];
export type PileList = components['schemas']['PileListOut'];
export type WordDetail = components['schemas']['WordDetail'];
export type WordSummary = components['schemas']['WordSummary'];

export type PileName = 'not_done' | 'revision' | 'done';

export function fetchPileCounts(signal?: AbortSignal): Promise<PileCounts> {
  return apiRequest<PileCounts>('/catalog/piles', { signal });
}

export function fetchPile(
  pile: PileName,
  params: { limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<PileList> {
  const query = new URLSearchParams();
  if (params.limit != null) query.set('limit', String(params.limit));
  if (params.offset != null) query.set('offset', String(params.offset));
  const suffix = query.toString() ? `?${query.toString()}` : '';
  return apiRequest<PileList>(`/catalog/piles/${pile}${suffix}`, { signal });
}

export function fetchWord(slug: string, signal?: AbortSignal): Promise<WordDetail> {
  return apiRequest<WordDetail>(`/catalog/words/${encodeURIComponent(slug)}`, { signal });
}
