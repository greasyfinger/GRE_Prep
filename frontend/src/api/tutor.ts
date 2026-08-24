import { apiRequest } from './client';
import type { components } from './schema';

export type TutorRequest = components['schemas']['TutorRequest'];
export type TutorResponse = components['schemas']['TutorResponseOut'];
export type ChatMessage = components['schemas']['ChatMessage'];
export type ChatRequest = components['schemas']['ChatRequest'];
export type ChatResponse = components['schemas']['ChatResponse'];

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

/**
 * Send a multi-turn chat message to the tutor for a word.
 *
 * `messages` is the full running conversation (newest last); the backend caps
 * history internally. Returns ChatResponse: {available, reply}. When
 * available=false the reply is empty — show a graceful inline note.
 */
export function sendChat(
  slug: string,
  messages: ChatMessage[],
  signal?: AbortSignal,
): Promise<ChatResponse> {
  return apiRequest<ChatResponse>(`/tutor/${encodeURIComponent(slug)}/chat`, {
    method: 'POST',
    body: { messages } satisfies ChatRequest,
    signal,
  });
}
