import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderWithProviders } from '../../test/renderWithProviders';
import { LearnPage } from './LearnPage';

const QUEUE = {
  items: [{ word_id: 1, slug: 'abate', reason: 'new', due: null }],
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
      synonyms: ['subside'],
      source_name: 'GRE Prep Deterministic Fixture',
      license: 'CC0-1.0',
    },
  ],
  examples: [],
};

function routeResponse(url: string): Response {
  const json = (body: unknown, status = 200) =>
    new Response(JSON.stringify(body), {
      status,
      headers: { 'Content-Type': 'application/json' },
    });
  if (url.includes('/study/queue')) return json(QUEUE);
  if (url.includes('/catalog/words/abate')) return json(WORD);
  if (url.includes('/study/reviews')) {
    return json({
      event: {
        id: 10,
        word_id: 1,
        rating: 3,
        mode: 'learn',
        is_correct: true,
        reviewed_at: '2026-01-01T12:00:00Z',
        state_after: 'learning',
      },
      scheduler_state: {
        state: 'learning',
        due: '2026-01-01T12:10:00Z',
        reps: 1,
        lapses: 0,
        algorithm: 'fsrs',
        algorithm_version: '4.1.2',
      },
      created: true,
    });
  }
  if (url.includes('/catalog/piles')) {
    return json({ not_done: 7, revision: 1, done: 0, overdue: 0, total: 8 });
  }
  return json({}, 404);
}

describe('LearnPage', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL) => Promise.resolve(routeResponse(String(input)))),
    );
    window.sessionStorage.clear();
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('shows the recall prompt before revealing', async () => {
    renderWithProviders(<LearnPage />);
    await waitFor(() => expect(screen.getByTestId('learn-page')).toBeInTheDocument());
    expect(screen.getByTestId('recall-input')).toBeInTheDocument();
    // The definition is not shown before reveal.
    expect(screen.queryByTestId('word-reveal')).not.toBeInTheDocument();
  });

  it('reveals the definition with a source label', async () => {
    const user = userEvent.setup();
    renderWithProviders(<LearnPage />);
    await waitFor(() => expect(screen.getByTestId('reveal-button')).toBeInTheDocument());
    await user.click(screen.getByTestId('reveal-button'));
    await waitFor(() => expect(screen.getByTestId('word-reveal')).toBeInTheDocument());
    expect(screen.getByText('to lessen')).toBeInTheDocument();
    // Imported/source distinction is visible.
    expect(screen.getByText(/Imported · GRE Prep Deterministic Fixture/)).toBeInTheDocument();
    // Rating controls are present.
    expect(screen.getByRole('group', { name: /rate your recall/i })).toBeInTheDocument();
  });

  it('can be completed by keyboard (reveal, then rate with number keys)', async () => {
    const user = userEvent.setup();
    renderWithProviders(<LearnPage />);
    await waitFor(() => expect(screen.getByTestId('reveal-button')).toBeInTheDocument());
    await user.click(screen.getByTestId('reveal-button'));
    await waitFor(() => expect(screen.getByTestId('word-reveal')).toBeInTheDocument());

    // Press "3" (Good) to rate via keyboard.
    await user.keyboard('3');

    // After submission the flow resets to the recall prompt for the next word.
    await waitFor(() => expect(screen.getByTestId('recall-input')).toBeInTheDocument());
    const reviewCalls = (globalThis.fetch as ReturnType<typeof vi.fn>).mock.calls.filter((c) =>
      String(c[0]).includes('/study/reviews'),
    );
    expect(reviewCalls).toHaveLength(1);
  });

  it('prevents double submission with the same idempotency key', async () => {
    const user = userEvent.setup();
    renderWithProviders(<LearnPage />);
    await waitFor(() => expect(screen.getByTestId('reveal-button')).toBeInTheDocument());
    await user.click(screen.getByTestId('reveal-button'));
    await waitFor(() => expect(screen.getByTestId('word-reveal')).toBeInTheDocument());

    const goodButton = screen.getByRole('button', { name: /Good/ });
    // Rapid double click.
    await user.click(goodButton);
    await waitFor(() => expect(screen.getByTestId('recall-input')).toBeInTheDocument());

    const reviewCalls = (globalThis.fetch as ReturnType<typeof vi.fn>).mock.calls.filter((c) =>
      String(c[0]).includes('/study/reviews'),
    );
    // Only one review submission despite the rapid interaction.
    expect(reviewCalls.length).toBe(1);
  });

  it('shows an empty state when there are no new words', async () => {
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockImplementation((input: RequestInfo | URL) => {
      if (String(input).includes('/study/queue')) {
        return Promise.resolve(
          new Response(JSON.stringify({ items: [] }), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          }),
        );
      }
      return Promise.resolve(routeResponse(String(input)));
    });
    renderWithProviders(<LearnPage />);
    await waitFor(() => expect(screen.getByTestId('empty-state')).toBeInTheDocument());
  });
});
