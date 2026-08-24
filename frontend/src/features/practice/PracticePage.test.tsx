/**
 * PracticePage tests.
 *
 * Covers:
 *   - Renders only the groups returned by the options endpoint.
 *   - Switching type triggers a new options fetch (query key changes).
 *   - practice-empty shown + Start disabled when total_eligible is too low for
 *     the selected game (quiz needs 4, matching needs 2).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderWithProviders } from '../../test/renderWithProviders';
import { PracticePage } from './PracticePage';

// ── fixtures ──────────────────────────────────────────────────────────────────

const OPTIONS_OK = {
  groups: [
    { group_number: 1, definition_count: 10, synonym_count: 8, eligible_count: 10 },
    { group_number: 2, definition_count: 5, synonym_count: 4, eligible_count: 5 },
  ],
  total_eligible: 15,
};

const OPTIONS_EMPTY = {
  groups: [],
  total_eligible: 0,
};

const OPTIONS_TOO_FEW_QUIZ = {
  groups: [{ group_number: 1, definition_count: 2, synonym_count: 1, eligible_count: 2 }],
  total_eligible: 2, // quiz needs 4
};

const OPTIONS_ENOUGH_MATCHING = {
  groups: [{ group_number: 1, definition_count: 2, synonym_count: 2, eligible_count: 2 }],
  total_eligible: 2, // matching needs 2 — exactly enough
};

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function installFetch(opts: { definition?: unknown; synonym?: unknown; both?: unknown } = {}) {
  vi.stubGlobal(
    'fetch',
    vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/study/games/options')) {
        if (url.includes('type=synonym')) return Promise.resolve(json(opts.synonym ?? OPTIONS_OK));
        if (url.includes('type=both')) return Promise.resolve(json(opts.both ?? OPTIONS_OK));
        return Promise.resolve(json(opts.definition ?? OPTIONS_OK));
      }
      return Promise.resolve(json({}, 404));
    }),
  );
}

// ── setup / teardown ─────────────────────────────────────────────────────────

beforeEach(() => {
  installFetch();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

// ── tests ─────────────────────────────────────────────────────────────────────

describe('PracticePage', () => {
  it('renders the practice page', async () => {
    renderWithProviders(<PracticePage />);
    expect(screen.getByTestId('practice-page')).toBeInTheDocument();
  });

  it('renders only the groups returned by the options endpoint', async () => {
    renderWithProviders(<PracticePage />);
    await waitFor(() =>
      expect(screen.getByTestId('group-option-1')).toBeInTheDocument(),
    );
    expect(screen.getByTestId('group-option-2')).toBeInTheDocument();
    // No group-option-3 since options only has groups 1 and 2
    expect(screen.queryByTestId('group-option-3')).not.toBeInTheDocument();
  });

  it('shows game-quiz and game-matching toggles', async () => {
    renderWithProviders(<PracticePage />);
    expect(screen.getByTestId('game-quiz')).toBeInTheDocument();
    expect(screen.getByTestId('game-matching')).toBeInTheDocument();
  });

  it('shows type toggles', async () => {
    renderWithProviders(<PracticePage />);
    expect(screen.getByTestId('type-definition')).toBeInTheDocument();
    expect(screen.getByTestId('type-synonym')).toBeInTheDocument();
    expect(screen.getByTestId('type-both')).toBeInTheDocument();
  });

  it('switching type refetches options (different URL)', async () => {
    const user = userEvent.setup();
    renderWithProviders(<PracticePage />);
    await waitFor(() => expect(screen.getByTestId('group-option-1')).toBeInTheDocument());

    const fetchMock = globalThis.fetch as ReturnType<typeof vi.fn>;
    const callsBefore = fetchMock.mock.calls.length;

    await user.click(screen.getByTestId('type-synonym'));

    // Should trigger a new fetch for synonym options
    await waitFor(() => {
      const newCalls = (fetchMock.mock.calls as Array<[RequestInfo | URL]>)
        .slice(callsBefore)
        .filter((c) => String(c[0]).includes('/study/games/options?type=synonym'));
      expect(newCalls.length).toBeGreaterThanOrEqual(1);
    });
  });

  it('shows practice-empty and disabled Start when total_eligible is zero', async () => {
    installFetch({ definition: OPTIONS_EMPTY });
    renderWithProviders(<PracticePage />);
    await waitFor(() => expect(screen.getByTestId('practice-empty')).toBeInTheDocument());
    expect(screen.getByTestId('start-game')).toBeDisabled();
  });

  it('shows practice-empty for quiz when total_eligible < 4', async () => {
    installFetch({ definition: OPTIONS_TOO_FEW_QUIZ });
    renderWithProviders(<PracticePage />);
    await waitFor(() => expect(screen.getByTestId('practice-empty')).toBeInTheDocument());
    expect(screen.getByTestId('start-game')).toBeDisabled();
  });

  it('does NOT show practice-empty for matching when total_eligible is exactly 2', async () => {
    const user = userEvent.setup();
    installFetch({ definition: OPTIONS_ENOUGH_MATCHING });
    renderWithProviders(<PracticePage />);
    // Switch to matching game
    await user.click(screen.getByTestId('game-matching'));
    // Wait for options to load
    await waitFor(() => expect(screen.getByTestId('group-option-1')).toBeInTheDocument());
    expect(screen.queryByTestId('practice-empty')).not.toBeInTheDocument();
    expect(screen.getByTestId('start-game')).not.toBeDisabled();
  });

  it('Start button is enabled when there are enough eligible words', async () => {
    renderWithProviders(<PracticePage />);
    await waitFor(() => expect(screen.getByTestId('group-option-1')).toBeInTheDocument());
    expect(screen.getByTestId('start-game')).not.toBeDisabled();
  });
});
