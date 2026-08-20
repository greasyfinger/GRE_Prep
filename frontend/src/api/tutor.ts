import { apiRequest } from './client';
import type { components } from './schema';

export type TutorRequest = components['schemas']['TutorRequest'];
export type TutorResponse = components['schemas']['TutorResponseOut'];

export type TutorActionName =
  | 'explain'
  | 'etymology'
  | 'examples'
  | 'compare'
  | 'mnemonic'
  | 'quiz';

/**
 * Ask the tutor about a word. The backend always responds 200 with an envelope;
 * `available: false` signals a graceful fallback (model down / timeout / could
 * not produce valid output) that the UI shows without blocking study.
 */
export function askTutor(
  slug: string,
  action: TutorActionName,
  instruction = '',
): Promise<TutorResponse> {
  return apiRequest<TutorResponse>(`/tutor/${encodeURIComponent(slug)}`, {
    method: 'POST',
    body: { action, instruction },
  });
}
