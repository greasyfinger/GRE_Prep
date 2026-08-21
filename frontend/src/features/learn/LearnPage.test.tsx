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

const GRADED_RESPONSE = {
  graded: true,
  attempt_id: 5,
  created: true,
  verdict: {
    grade: 'good',
    correction: '',
    matched_points: ['to lessen'],
    missed_points: [],
    confidence: 0.9,
  },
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
};

function routeResponse(url: string): Response {
  const json = (body: unknown, status = 200) =>
    new Response(JSON.stringify(body), {
      status,
      headers: { 'Content-Type': 'application/json' },
    });
  if (url.includes('/study/queue')) return json(QUEUE);
  if (url.includes('/catalog/words/abate')) return json(WORD);
  if (url.includes('/study/reviews')) return json(GRADED_RESPONSE);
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

  it('asks for the learner understanding before revealing (blind recall)', async () => {
    renderWithProviders(<LearnPage />);
    await waitFor(() => expect(screen.getByTestId('learn-page')).toBeInTheDocument());
    expect(screen.getByTestId('understanding-input')).toBeInTheDocument();
    // The definition and verdict are not shown before submitting.
    expect(screen.queryByTestId('word-reveal')).not.toBeInTheDocument();
    expect(screen.queryByTestId('judge-verdict')).not.toBeInTheDocument();
  });

  it('has no self-score control anywhere in the flow', async () => {
    const user = userEvent.setup();
    renderWithProviders(<LearnPage />);
    await waitFor(() => expect(screen.getByTestId('understanding-input')).toBeInTheDocument());
    // Before submit: no rating group.
    expect(screen.queryByRole('group', { name: /rate/i })).not.toBeInTheDocument();
    await user.type(screen.getByRole('textbox'), 'to lessen');
    await user.click(screen.getByTestId('submit-understanding'));
    await waitFor(() => expect(screen.getByTestId('judge-verdict')).toBeInTheDocument());
    // After grading: still no Again/Hard/Good/Easy self-score buttons.
    expect(screen.queryByRole('button', { name: /^Good$/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('group', { name: /recall/i })).not.toBeInTheDocument();
  });

  it('grades the typed understanding then reveals the definition + verdict', async () => {
    const user = userEvent.setup();
    renderWithProviders(<LearnPage />);
    await waitFor(() => expect(screen.getByTestId('understanding-input')).toBeInTheDocument());
    await user.type(screen.getByRole('textbox'), 'to lessen or die down');
    await user.click(screen.getByTestId('submit-understanding'));

    // Judge verdict shown (grade + generated label), definition revealed.
    await waitFor(() => expect(screen.getByTestId('judge-verdict')).toBeInTheDocument());
    expect(screen.getByTestId('judge-grade')).toHaveTextContent(/Good/i);
    expect(screen.getByTestId('generated-label')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByTestId('word-reveal')).toBeInTheDocument());
    expect(screen.getByText('to lessen')).toBeInTheDocument();

    // Exactly one review submission.
    const reviewCalls = (globalThis.fetch as ReturnType<typeof vi.fn>).mock.calls.filter((c) =>
      String(c[0]).includes('/study/reviews'),
    );
    expect(reviewCalls).toHaveLength(1);
  });

  it('prevents double submission with the same idempotency key', async () => {
    const user = userEvent.setup();
    renderWithProviders(<LearnPage />);
    await waitFor(() => expect(screen.getByTestId('understanding-input')).toBeInTheDocument());
    await user.type(screen.getByRole('textbox'), 'to lessen');
    const submit = screen.getByTestId('submit-understanding');
    // Rapid double click.
    await user.click(submit);
    await waitFor(() => expect(screen.getByTestId('judge-verdict')).toBeInTheDocument());

    const reviewCalls = (globalThis.fetch as ReturnType<typeof vi.fn>).mock.calls.filter((c) =>
      String(c[0]).includes('/study/reviews'),
    );
    expect(reviewCalls.length).toBe(1);
  });

  it('renders an ungraded notice when the judge is unavailable', async () => {
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockImplementation((input: RequestInfo | URL) => {
      const u = String(input);
      if (u.includes('/study/reviews')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({ graded: false, attempt_id: 6, created: true, verdict: null, event: null, scheduler_state: null }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          ),
        );
      }
      return Promise.resolve(routeResponse(u));
    });
    const user = userEvent.setup();
    renderWithProviders(<LearnPage />);
    await waitFor(() => expect(screen.getByTestId('understanding-input')).toBeInTheDocument());
    await user.type(screen.getByRole('textbox'), 'to lessen');
    await user.click(screen.getByTestId('submit-understanding'));
    await waitFor(() => expect(screen.getByTestId('ungraded-notice')).toBeInTheDocument());
    expect(screen.queryByTestId('judge-verdict')).not.toBeInTheDocument();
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
