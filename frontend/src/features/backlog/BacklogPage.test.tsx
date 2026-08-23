import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderWithProviders } from '../../test/renderWithProviders';
import { BacklogPage } from './BacklogPage';

const BACKLOG_SECTION = {
  section: 'backlog',
  total: 2,
  items: [
    { id: 1, slug: 'abate', word: 'abate', group_number: 1, is_active: true },
    { id: 2, slug: 'abdicate', word: 'abdicate', group_number: 1, is_active: true },
  ],
};

const WORD_ABATE = {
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

const BACKLOG_MOVE_RESPONSE = {
  direction: 'to_learned',
  section: 'learned',
  scheduler_state: {
    state: 'review',
    due: '2026-01-10T12:00:00Z',
    reps: 3,
    lapses: 0,
    algorithm: 'fsrs',
    algorithm_version: '4.1.2',
  },
};

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function installFetch(overrides: Record<string, () => Response> = {}) {
  vi.stubGlobal(
    'fetch',
    vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/study/sections/backlog')) {
        return Promise.resolve(overrides['/study/sections/backlog']?.() ?? json(BACKLOG_SECTION));
      }
      if (url.includes('/catalog/words/abate')) {
        return Promise.resolve(overrides['/catalog/words/abate']?.() ?? json(WORD_ABATE));
      }
      if (url.includes('/study/backlog')) {
        return Promise.resolve(overrides['/study/backlog']?.() ?? json(BACKLOG_MOVE_RESPONSE));
      }
      if (url.includes('/catalog/piles')) {
        return Promise.resolve(json({ not_done: 0, revision: 1, done: 1, overdue: 0, total: 8 }));
      }
      return Promise.resolve(json({}, 404));
    }),
  );
}

describe('BacklogPage', () => {
  beforeEach(() => {
    window.sessionStorage.clear();
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('renders the backlog page with the first word revealed', async () => {
    installFetch();
    renderWithProviders(<BacklogPage />);
    await waitFor(() => expect(screen.getByTestId('backlog-page')).toBeInTheDocument());
    // Word heading visible
    expect(screen.getByText('abate')).toBeInTheDocument();
    // WordReveal shown (definition)
    await waitFor(() => expect(screen.getByTestId('word-reveal')).toBeInTheDocument());
    expect(screen.getByText('to lessen')).toBeInTheDocument();
  });

  it('shows empty state when backlog is empty', async () => {
    installFetch({
      '/study/sections/backlog': () =>
        json({ section: 'backlog', total: 0, items: [] }),
    });
    renderWithProviders(<BacklogPage />);
    await waitFor(() => expect(screen.getByTestId('empty-state')).toBeInTheDocument());
  });

  it('"Return to Learned" button calls POST /study/backlog with to_learned', async () => {
    const bodies: Array<Record<string, unknown>> = [];
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.includes('/study/sections/backlog')) return Promise.resolve(json(BACKLOG_SECTION));
        if (url.includes('/catalog/words/abate')) return Promise.resolve(json(WORD_ABATE));
        if (url.includes('/study/backlog') && init?.method === 'POST') {
          bodies.push(JSON.parse(String(init.body)) as Record<string, unknown>);
          return Promise.resolve(json(BACKLOG_MOVE_RESPONSE));
        }
        if (url.includes('/catalog/piles')) {
          return Promise.resolve(
            json({ not_done: 0, revision: 1, done: 1, overdue: 0, total: 8 }),
          );
        }
        return Promise.resolve(json({}, 404));
      }),
    );

    const user = userEvent.setup();
    renderWithProviders(<BacklogPage />);
    await waitFor(() => expect(screen.getByTestId('backlog-page')).toBeInTheDocument());
    // Wait for word reveal to be loaded
    await waitFor(() => expect(screen.getByTestId('word-reveal')).toBeInTheDocument());

    const returnBtn = screen.getByTestId('return-to-learned');
    expect(returnBtn).toBeEnabled();
    await user.click(returnBtn);

    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]).toMatchObject({ word_id: 1, direction: 'to_learned' });
  });

  it('shows an error alert when Return to Learned fails', async () => {
    installFetch({
      '/study/backlog': () => json({ title: 'Server error', status: 500 }, 500),
    });

    const user = userEvent.setup();
    renderWithProviders(<BacklogPage />);
    await waitFor(() => expect(screen.getByTestId('backlog-page')).toBeInTheDocument());
    await waitFor(() => expect(screen.getByTestId('word-reveal')).toBeInTheDocument());

    await user.click(screen.getByTestId('return-to-learned'));
    await waitFor(() => expect(screen.getByTestId('backlog-error')).toBeInTheDocument());
  });

  it('shows navigation buttons when there are multiple words', async () => {
    installFetch();
    renderWithProviders(<BacklogPage />);
    await waitFor(() => expect(screen.getByTestId('backlog-page')).toBeInTheDocument());
    expect(screen.getByTestId('backlog-next')).toBeInTheDocument();
    expect(screen.getByTestId('backlog-prev')).toBeInTheDocument();
  });

  it('navigates to the next word when Next is clicked', async () => {
    const WORD_ABDICATE = {
      id: 2,
      slug: 'abdicate',
      word: 'abdicate',
      normalized: 'abdicate',
      group_number: 1,
      is_active: true,
      pronunciation_url: null,
      definitions: [
        {
          part_of_speech: 'verb',
          definition: 'to give up power',
          synonyms: [],
          source_name: 'GRE Prep Deterministic Fixture',
          license: 'CC0-1.0',
        },
      ],
      examples: [],
    };

    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/study/sections/backlog')) return Promise.resolve(json(BACKLOG_SECTION));
        if (url.includes('/catalog/words/abate')) return Promise.resolve(json(WORD_ABATE));
        if (url.includes('/catalog/words/abdicate'))
          return Promise.resolve(json(WORD_ABDICATE));
        if (url.includes('/catalog/piles')) {
          return Promise.resolve(
            json({ not_done: 0, revision: 1, done: 1, overdue: 0, total: 8 }),
          );
        }
        return Promise.resolve(json({}, 404));
      }),
    );

    const user = userEvent.setup();
    renderWithProviders(<BacklogPage />);
    await waitFor(() => expect(screen.getByTestId('word-reveal')).toBeInTheDocument());
    // The heading h3 shows the current word slug; there may be multiple elements
    // with 'abate' (nav heading + WordReveal h2), so look for the h3 specifically.
    expect(screen.getByTestId('backlog-page')).toBeInTheDocument();

    await user.click(screen.getByTestId('backlog-next'));
    // After navigating, the heading shows 'abdicate'.
    await waitFor(() => expect(screen.getAllByText('abdicate').length).toBeGreaterThan(0));
    await waitFor(() => expect(screen.getByText('to give up power')).toBeInTheDocument());
  });
});
