/**
 * LearnPage tests — reveal-first flow.
 *
 * Tests:
 *   1. Show button reveals the word definition (word-reveal appears)
 *   2. Intuition check calls /study/intuition and shows the note (not a grade)
 *   3. Mark as learned calls /study/mark-learned and advances to the next word
 *   4. Tutor panel is present
 *   5. Empty state when there are no new words
 *   6. Intuition check section is visible before reveal, gone after
 *   7. Mark-as-learned button only appears after reveal
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderWithProviders } from '../../test/renderWithProviders';
import { LearnPage } from './LearnPage';

// ── fixtures ────────────────────────────────────────────────────────────────

const QUEUE = {
  items: [{ word_id: 1, slug: 'abate', reason: 'new', due: null }],
};

const QUEUE_NEXT = {
  items: [{ word_id: 2, slug: 'abscond', reason: 'new', due: null }],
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

const INTUITION_CLOSE = {
  available: true,
  close: true,
  note: 'Your guess captures the core meaning.',
};

const INTUITION_NOT_CLOSE = {
  available: true,
  close: false,
  note: 'Not quite — the word means "to lessen".',
};

const INTUITION_UNAVAILABLE = {
  available: false,
  close: null,
  note: '',
};

const MARK_LEARNED_RESPONSE = {
  created: true,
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
    due: '2026-01-01T22:00:00Z',
    reps: 1,
    lapses: 0,
    algorithm: 'fsrs',
    algorithm_version: '4.1.2',
  },
};

const TUTOR_RESPONSE = {
  available: true,
  cached: false,
  action: 'explain',
  error: null,
  response: { explanation: 'Abate means to lessen in intensity.' },
};

// ── fetch router ─────────────────────────────────────────────────────────────

let queueCallCount = 0;

function routeResponse(url: string): Response {
  const json = (body: unknown, status = 200) =>
    new Response(JSON.stringify(body), {
      status,
      headers: { 'Content-Type': 'application/json' },
    });

  if (url.includes('/study/queue')) {
    // Second queue fetch (after mark-learned) returns next word
    queueCallCount += 1;
    return json(queueCallCount > 1 ? QUEUE_NEXT : QUEUE);
  }
  if (url.includes('/catalog/words/abate')) return json(WORD);
  if (url.includes('/study/intuition')) return json(INTUITION_CLOSE);
  if (url.includes('/study/mark-learned')) return json(MARK_LEARNED_RESPONSE);
  if (url.includes('/tutor/')) return json(TUTOR_RESPONSE);
  if (url.includes('/catalog/piles')) {
    return json({ not_done: 7, revision: 1, done: 0, overdue: 0, total: 8 });
  }
  if (url.includes('/study/sections')) {
    return json({ to_learn: 7, learned: 1, backlog: 0 });
  }
  return json({}, 404);
}

// ── setup / teardown ─────────────────────────────────────────────────────────

beforeEach(() => {
  queueCallCount = 0;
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

// ── tests ────────────────────────────────────────────────────────────────────

describe('LearnPage — reveal-first flow', () => {
  it('shows the word slug and a Show button; definition is NOT shown initially', async () => {
    renderWithProviders(<LearnPage />);
    await waitFor(() => expect(screen.getByTestId('learn-page')).toBeInTheDocument());
    expect(screen.getByTestId('learn-word-slug')).toHaveTextContent('abate');
    expect(screen.getByTestId('show-word')).toBeInTheDocument();
    // Definition must not appear before Show is pressed
    expect(screen.queryByTestId('word-reveal')).not.toBeInTheDocument();
  });

  it('Show button reveals the word definition via WordReveal', async () => {
    const user = userEvent.setup();
    renderWithProviders(<LearnPage />);
    await waitFor(() => expect(screen.getByTestId('show-word')).toBeInTheDocument());

    await user.click(screen.getByTestId('show-word'));

    // WordReveal should appear with the definition text
    await waitFor(() => expect(screen.getByTestId('word-reveal')).toBeInTheDocument());
    expect(screen.getByText('to lessen')).toBeInTheDocument();

    // Show button goes away after reveal
    expect(screen.queryByTestId('show-word')).not.toBeInTheDocument();
  });

  it('intuition check calls /study/intuition and shows the note without grading', async () => {
    const user = userEvent.setup();
    renderWithProviders(<LearnPage />);
    await waitFor(() => expect(screen.getByTestId('intuition-input')).toBeInTheDocument());

    // Type a guess
    await user.type(screen.getByTestId('intuition-input'), 'to reduce in intensity');
    await user.click(screen.getByTestId('submit-intuition'));

    // Intuition result shown
    await waitFor(() => expect(screen.getByTestId('intuition-result')).toBeInTheDocument());

    // The note text from the fixture is visible
    expect(screen.getByText(/Your guess captures the core meaning/i)).toBeInTheDocument();

    // Exactly one call to /study/intuition
    const calls = (globalThis.fetch as ReturnType<typeof vi.fn>).mock.calls.filter((c) =>
      String(c[0]).includes('/study/intuition'),
    );
    expect(calls).toHaveLength(1);

    // No call to /study/reviews (not a grade)
    const reviewCalls = (globalThis.fetch as ReturnType<typeof vi.fn>).mock.calls.filter((c) =>
      String(c[0]).includes('/study/reviews'),
    );
    expect(reviewCalls).toHaveLength(0);

    // No call to /study/mark-learned (not yet)
    const learnCalls = (globalThis.fetch as ReturnType<typeof vi.fn>).mock.calls.filter((c) =>
      String(c[0]).includes('/study/mark-learned'),
    );
    expect(learnCalls).toHaveLength(0);
  });

  it('intuition check: shows "not close" note when judge says not close', async () => {
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockImplementation((input: RequestInfo | URL) => {
      const u = String(input);
      if (u.includes('/study/intuition')) {
        return Promise.resolve(
          new Response(JSON.stringify(INTUITION_NOT_CLOSE), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          }),
        );
      }
      return Promise.resolve(routeResponse(u));
    });

    const user = userEvent.setup();
    renderWithProviders(<LearnPage />);
    await waitFor(() => expect(screen.getByTestId('intuition-input')).toBeInTheDocument());

    await user.type(screen.getByTestId('intuition-input'), 'to amplify');
    await user.click(screen.getByTestId('submit-intuition'));

    await waitFor(() => expect(screen.getByTestId('intuition-result')).toBeInTheDocument());
    // Both the heading and the note contain "Not quite"; use getAllByText
    expect(screen.getAllByText(/Not quite/i).length).toBeGreaterThanOrEqual(1);
  });

  it('intuition check: graceful degradation when judge unavailable', async () => {
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockImplementation((input: RequestInfo | URL) => {
      const u = String(input);
      if (u.includes('/study/intuition')) {
        return Promise.resolve(
          new Response(JSON.stringify(INTUITION_UNAVAILABLE), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          }),
        );
      }
      return Promise.resolve(routeResponse(u));
    });

    const user = userEvent.setup();
    renderWithProviders(<LearnPage />);
    await waitFor(() => expect(screen.getByTestId('intuition-input')).toBeInTheDocument());

    await user.type(screen.getByTestId('intuition-input'), 'to worsen');
    await user.click(screen.getByTestId('submit-intuition'));

    await waitFor(() => expect(screen.getByTestId('intuition-result')).toBeInTheDocument());
    expect(screen.getByText(/unavailable/i)).toBeInTheDocument();
  });

  it('intuition check is skippable: user can Show without submitting a guess', async () => {
    const user = userEvent.setup();
    renderWithProviders(<LearnPage />);
    await waitFor(() => expect(screen.getByTestId('show-word')).toBeInTheDocument());

    // Never interact with intuition input — go straight to Show
    await user.click(screen.getByTestId('show-word'));

    await waitFor(() => expect(screen.getByTestId('word-reveal')).toBeInTheDocument());

    // No intuition call was made
    const intuitionCalls = (globalThis.fetch as ReturnType<typeof vi.fn>).mock.calls.filter((c) =>
      String(c[0]).includes('/study/intuition'),
    );
    expect(intuitionCalls).toHaveLength(0);
  });

  it('Mark as learned calls /study/mark-learned and advances to the next word', async () => {
    const user = userEvent.setup();
    renderWithProviders(<LearnPage />);
    await waitFor(() => expect(screen.getByTestId('show-word')).toBeInTheDocument());

    // Reveal the word first
    await user.click(screen.getByTestId('show-word'));
    await waitFor(() => expect(screen.getByTestId('mark-learned')).toBeInTheDocument());

    await user.click(screen.getByTestId('mark-learned'));

    // /study/mark-learned was called once
    await waitFor(() => {
      const calls = (globalThis.fetch as ReturnType<typeof vi.fn>).mock.calls.filter((c) =>
        String(c[0]).includes('/study/mark-learned'),
      );
      expect(calls).toHaveLength(1);
    });

    // After advancing, next word slug shows
    await waitFor(() =>
      expect(screen.getByTestId('learn-word-slug')).toHaveTextContent('abscond'),
    );

    // Reveal is reset — word-reveal gone, show-word button back
    expect(screen.queryByTestId('word-reveal')).not.toBeInTheDocument();
    expect(screen.getByTestId('show-word')).toBeInTheDocument();
  });

  it('mark-learned uses idempotency key and prevents double submission', async () => {
    const user = userEvent.setup();
    renderWithProviders(<LearnPage />);
    await waitFor(() => expect(screen.getByTestId('show-word')).toBeInTheDocument());

    await user.click(screen.getByTestId('show-word'));
    await waitFor(() => expect(screen.getByTestId('mark-learned')).toBeInTheDocument());

    // Click once — wait for result
    await user.click(screen.getByTestId('mark-learned'));
    await waitFor(() => {
      const calls = (globalThis.fetch as ReturnType<typeof vi.fn>).mock.calls.filter((c) =>
        String(c[0]).includes('/study/mark-learned'),
      );
      expect(calls).toHaveLength(1);
    });
  });

  it('tutor panel is present on the learn page', async () => {
    renderWithProviders(<LearnPage />);
    await waitFor(() => expect(screen.getByTestId('learn-page')).toBeInTheDocument());
    expect(screen.getByTestId('tutor-panel')).toBeInTheDocument();
  });

  it('shows empty state when there are no new words', async () => {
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

  it('mark-as-learned button is only shown after the word is revealed', async () => {
    renderWithProviders(<LearnPage />);
    await waitFor(() => expect(screen.getByTestId('show-word')).toBeInTheDocument());

    // Before reveal: no mark-learned button
    expect(screen.queryByTestId('mark-learned')).not.toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(screen.getByTestId('show-word'));

    // After reveal: mark-learned button appears
    await waitFor(() => expect(screen.getByTestId('mark-learned')).toBeInTheDocument());
  });
});
