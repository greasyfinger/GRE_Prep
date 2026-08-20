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

function reviewResponse(state: string, isCorrect: boolean): unknown {
  return {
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
    created: true,
  };
}

interface Handlers {
  review?: (url: string) => Response;
}

function installFetch(handlers: Handlers = {}) {
  vi.stubGlobal(
    'fetch',
    vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/study/queue')) return Promise.resolve(json(DUE_QUEUE));
      if (url.includes('/catalog/words/abate')) return Promise.resolve(json(WORD));
      if (url.includes('/study/reviews')) {
        if (handlers.review) return Promise.resolve(handlers.review(url));
        return Promise.resolve(json(reviewResponse('review', true)));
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

  it('reveals a due word and shows keyboard-labeled rating controls', async () => {
    installFetch();
    const user = userEvent.setup();
    renderWithProviders(<ReviewPage />);
    await waitFor(() => expect(screen.getByTestId('reveal-button')).toBeInTheDocument());
    await user.click(screen.getByTestId('reveal-button'));
    await waitFor(() => expect(screen.getByTestId('word-reveal')).toBeInTheDocument());
    const group = screen.getByRole('group', { name: /rate your recall/i });
    expect(group).toBeInTheDocument();
    // Each rating button names its keyboard shortcut in its label.
    expect(screen.getByRole('button', { name: /Again \(1\)/ })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Easy \(4\)/ })).toBeInTheDocument();
  });

  it('correct workflow shows the resulting schedule state', async () => {
    installFetch({ review: () => json(reviewResponse('review', true)) });
    const user = userEvent.setup();
    renderWithProviders(<ReviewPage />);
    await waitFor(() => expect(screen.getByTestId('reveal-button')).toBeInTheDocument());
    await user.click(screen.getByTestId('reveal-button'));
    await waitFor(() => expect(screen.getByTestId('word-reveal')).toBeInTheDocument());
    await user.keyboard('3'); // Good

    const feedback = await screen.findByTestId('result-feedback');
    expect(feedback).toHaveAttribute('data-state', 'review');
    expect(feedback).toHaveTextContent(/Correct/);
  });

  it('incorrect workflow shows relearning feedback', async () => {
    installFetch({ review: () => json(reviewResponse('relearning', false)) });
    const user = userEvent.setup();
    renderWithProviders(<ReviewPage />);
    await waitFor(() => expect(screen.getByTestId('reveal-button')).toBeInTheDocument());
    await user.click(screen.getByTestId('reveal-button'));
    await waitFor(() => expect(screen.getByTestId('word-reveal')).toBeInTheDocument());
    await user.keyboard('1'); // Again

    const feedback = await screen.findByTestId('result-feedback');
    expect(feedback).toHaveAttribute('data-state', 'relearning');
    expect(feedback).toHaveTextContent(/relearning/i);
  });

  it('does not lose the due item when the submission fails', async () => {
    installFetch({ review: () => json({ title: 'Server error', status: 500 }, 500) });
    const user = userEvent.setup();
    renderWithProviders(<ReviewPage />);
    await waitFor(() => expect(screen.getByTestId('reveal-button')).toBeInTheDocument());
    await user.click(screen.getByTestId('reveal-button'));
    await waitFor(() => expect(screen.getByTestId('word-reveal')).toBeInTheDocument());
    await user.keyboard('3');

    // An error is shown and the word is still present to re-rate (not dropped).
    await waitFor(() => expect(screen.getByTestId('review-error')).toBeInTheDocument());
    expect(screen.getByTestId('word-reveal')).toBeInTheDocument();
    expect(screen.getByRole('group', { name: /rate your recall/i })).toBeInTheDocument();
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
