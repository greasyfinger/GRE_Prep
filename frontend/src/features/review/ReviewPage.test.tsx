import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderWithProviders } from '../../test/renderWithProviders';
import { ReviewPage } from './ReviewPage';

const DUE_QUEUE = {
  items: [{ word_id: 1, slug: 'abate', reason: 'overdue', due: '2025-12-30T12:00:00Z' }],
};
const WORD = {
  id: 1,
  slug: 'abate',
  word: 'abate',
  normalized: 'abate',
  group_number: 1,
  is_active: true,
  pronunciation_url: null,
  definitions: [
    {
      part_of_speech: 'verb',
      definition: 'to lessen',
      synonyms: [],
      source_name: 'GRE Prep Deterministic Fixture',
      license: 'CC0-1.0',
    },
  ],
  examples: [],
};

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function verdictResponse(grade: string, isCorrect: boolean, state: string): unknown {
  return {
    graded: true,
    attempt_id: 7,
    created: true,
    verdict: {
      grade,
      correction: isCorrect ? '' : 'Abate means to lessen, not to grow.',
      matched_points: isCorrect ? ['to lessen'] : [],
      missed_points: isCorrect ? [] : ['means to lessen'],
      confidence: 0.9,
    },
    event: {
      id: 10,
      word_id: 1,
      rating: isCorrect ? 3 : 1,
      mode: 'recall',
      is_correct: isCorrect,
      reviewed_at: '2026-01-01T12:00:00Z',
      state_after: state,
    },
    scheduler_state: {
      state,
      due: '2026-01-05T12:00:00Z',
      reps: 2,
      lapses: isCorrect ? 0 : 1,
      algorithm: 'fsrs',
      algorithm_version: '4.1.2',
    },
  };
}

interface Handlers {
  review?: (url: string) => Response;
  skip?: (url: string) => Response;
}

function skipResponse(): unknown {
  return {
    graded: false,
    attempt_id: 8,
    created: true,
    verdict: null,
    event: {
      id: 11,
      word_id: 1,
      rating: 1,
      mode: 'skip',
      is_correct: false,
      reviewed_at: '2026-01-01T12:00:00Z',
      state_after: 'relearning',
    },
    scheduler_state: {
      state: 'relearning',
      due: '2026-01-01T12:10:00Z',
      reps: 2,
      lapses: 1,
      algorithm: 'fsrs',
      algorithm_version: '4.1.2',
    },
  };
}

function installFetch(handlers: Handlers = {}) {
  vi.stubGlobal(
    'fetch',
    vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/study/queue')) return Promise.resolve(json(DUE_QUEUE));
      if (url.includes('/catalog/words/abate')) return Promise.resolve(json(WORD));
      if (url.includes('/study/skip')) {
        if (handlers.skip) return Promise.resolve(handlers.skip(url));
        return Promise.resolve(json(skipResponse()));
      }
      if (url.includes('/study/reviews')) {
        if (handlers.review) return Promise.resolve(handlers.review(url));
        return Promise.resolve(json(verdictResponse('good', true, 'review')));
      }
      if (url.includes('/catalog/piles')) {
        return Promise.resolve(json({ not_done: 0, revision: 1, done: 0, overdue: 1, total: 8 }));
      }
      return Promise.resolve(json({}, 404));
    }),
  );
}

describe('ReviewPage', () => {
  beforeEach(() => {
    window.sessionStorage.clear();
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('asks for the understanding of a due word, with no self-score control', async () => {
    installFetch();
    renderWithProviders(<ReviewPage />);
    await waitFor(() => expect(screen.getByTestId('understanding-input')).toBeInTheDocument());
    expect(screen.queryByTestId('word-reveal')).not.toBeInTheDocument();
    expect(screen.queryByRole('group', { name: /rate/i })).not.toBeInTheDocument();
  });

  it('correct understanding shows a positive judge verdict + reveal', async () => {
    installFetch({ review: () => json(verdictResponse('good', true, 'review')) });
    const user = userEvent.setup();
    renderWithProviders(<ReviewPage />);
    await waitFor(() => expect(screen.getByTestId('understanding-input')).toBeInTheDocument());
    await user.type(screen.getByRole('textbox'), 'to lessen');
    await user.click(screen.getByTestId('submit-understanding'));

    const verdict = await screen.findByTestId('judge-verdict');
    expect(verdict).toHaveAttribute('data-grade', 'good');
    expect(screen.getByTestId('generated-label')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByTestId('word-reveal')).toBeInTheDocument());
  });

  it('wrong understanding shows an "again" verdict with the correction', async () => {
    installFetch({ review: () => json(verdictResponse('again', false, 'relearning')) });
    const user = userEvent.setup();
    renderWithProviders(<ReviewPage />);
    await waitFor(() => expect(screen.getByTestId('understanding-input')).toBeInTheDocument());
    await user.type(screen.getByRole('textbox'), 'to grow larger');
    await user.click(screen.getByTestId('submit-understanding'));

    const verdict = await screen.findByTestId('judge-verdict');
    expect(verdict).toHaveAttribute('data-grade', 'again');
    expect(screen.getByTestId('judge-correction')).toHaveTextContent(/lessen, not to grow/i);
  });

  it('does not lose the due item when the submission fails', async () => {
    installFetch({ review: () => json({ title: 'Server error', status: 500 }, 500) });
    const user = userEvent.setup();
    renderWithProviders(<ReviewPage />);
    await waitFor(() => expect(screen.getByTestId('understanding-input')).toBeInTheDocument());
    await user.type(screen.getByRole('textbox'), 'to lessen');
    await user.click(screen.getByTestId('submit-understanding'));

    // An error is shown and the word is still present to re-submit (not dropped).
    await waitFor(() => expect(screen.getByTestId('review-error')).toBeInTheDocument());
    expect(screen.getByTestId('understanding-input')).toBeInTheDocument();
  });

  it('uses a fresh idempotency key when the same word is reviewed again', async () => {
    // Regression: the key used to be pinned to word_id forever, so a word
    // recurring in the queue (e.g. relearning) reused the same key and the
    // backend replayed the old event — the schedule silently stalled.
    const bodies: Array<Record<string, unknown>> = [];
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.includes('/study/queue')) return Promise.resolve(json(DUE_QUEUE));
        if (url.includes('/catalog/words/abate')) return Promise.resolve(json(WORD));
        if (url.includes('/study/reviews')) {
          bodies.push(JSON.parse(String(init?.body)) as Record<string, unknown>);
          return Promise.resolve(json(verdictResponse('again', false, 'relearning')));
        }
        if (url.includes('/catalog/piles')) {
          return Promise.resolve(json({ not_done: 0, revision: 1, done: 0, overdue: 1, total: 8 }));
        }
        return Promise.resolve(json({}, 404));
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<ReviewPage />);

    // First review of the (same) due word.
    await waitFor(() => expect(screen.getByTestId('understanding-input')).toBeInTheDocument());
    await user.type(screen.getByRole('textbox'), 'to grow');
    await user.click(screen.getByTestId('submit-understanding'));
    await screen.findByTestId('judge-verdict');

    // Continue -> the same word is still due; review it again.
    await user.click(screen.getByTestId('next-word'));
    await waitFor(() => expect(screen.getByTestId('understanding-input')).toBeInTheDocument());
    await user.type(screen.getByRole('textbox'), 'to grow again');
    await user.click(screen.getByTestId('submit-understanding'));
    await waitFor(() => expect(bodies).toHaveLength(2));

    const [firstBody, secondBody] = bodies;
    expect(firstBody?.idempotency_key).toBeTruthy();
    expect(secondBody?.idempotency_key).toBeTruthy();
    expect(secondBody?.idempotency_key).not.toBe(firstBody?.idempotency_key);
    // And the request carries the typed understanding, never a self-chosen rating.
    expect(firstBody).not.toHaveProperty('rating');
    expect(firstBody?.understanding_text).toBeTruthy();
  });

  it('lets the learner skip with no answer, giving the lowest score offline', async () => {
    const bodies: Array<{ url: string; body: Record<string, unknown> }> = [];
    installFetch({
      skip: (url) => {
        void url;
        return json(skipResponse());
      },
    });
    // Capture the skip request body by wrapping fetch after install.
    const original = globalThis.fetch as unknown as (
      input: RequestInfo | URL,
      init?: RequestInit,
    ) => Promise<Response>;
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.includes('/study/skip') && init?.body) {
          bodies.push({ url, body: JSON.parse(String(init.body)) as Record<string, unknown> });
        }
        return original(input, init);
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<ReviewPage />);
    await waitFor(() => expect(screen.getByTestId('understanding-input')).toBeInTheDocument());

    // Skip is available without typing anything.
    const skip = screen.getByTestId('skip-review');
    expect(skip).toBeEnabled();
    await user.click(skip);

    // The word is revealed and the ungraded (schedule-changed) notice shows;
    // the skip request sent no understanding text.
    await waitFor(() => expect(screen.getByTestId('word-reveal')).toBeInTheDocument());
    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]?.body).not.toHaveProperty('understanding_text');
    expect(bodies[0]?.body?.idempotency_key).toBeTruthy();
  });

  it('shows an empty state when nothing is due', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/study/queue')) return Promise.resolve(json({ items: [] }));
        return Promise.resolve(json({}, 404));
      }),
    );
    renderWithProviders(<ReviewPage />);
    await waitFor(() => expect(screen.getByTestId('empty-state')).toBeInTheDocument());
  });
});
