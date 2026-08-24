/**
 * MatchingGame tests.
 *
 * Covers:
 *   - Renders word and meaning columns.
 *   - A correct pair locks (match-result shows correct).
 *   - A wrong pair shows wrong feedback.
 *   - not_enough shows the practice-empty empty state.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderWithProviders } from '../../test/renderWithProviders';
import { MatchingGame } from './MatchingGame';

// ── fixtures ──────────────────────────────────────────────────────────────────

/**
 * A matching round with a predictable shuffle.
 *
 * The shuffle is seeded by the component's internal seed (Math.random-based),
 * so we cannot predict the exact column order in tests. Instead we use a
 * small round (2 pairs) and test by clicking the word then iterating over
 * meanings until we find the right one (or use data-testid attributes to
 * map back to the correct pair index).
 */
const MATCHING_ROUND = {
  not_enough: false,
  needed: 2,
  available: 5,
  pairs: [
    { word: 'abate', slug: 'abate', kind: 'definition', match_text: 'to lessen', group_number: 1 },
    { word: 'abscond', slug: 'abscond', kind: 'definition', match_text: 'to flee', group_number: 1 },
  ],
};

const MATCHING_NOT_ENOUGH = {
  not_enough: true,
  needed: 2,
  available: 1,
  pairs: [],
};

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function installFetch(matchingData: unknown = MATCHING_ROUND) {
  vi.stubGlobal(
    'fetch',
    vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/study/games/matching')) return Promise.resolve(json(matchingData));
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

describe('MatchingGame', () => {
  it('renders word and meaning columns', async () => {
    renderWithProviders(<MatchingGame type="definition" groups={[]} onPlayAgain={() => {}} />);

    // Wait for both columns to appear
    await waitFor(() => expect(screen.getByTestId('match-word-0')).toBeInTheDocument());
    expect(screen.getByTestId('match-word-1')).toBeInTheDocument();
    expect(screen.getByTestId('match-meaning-0')).toBeInTheDocument();
    expect(screen.getByTestId('match-meaning-1')).toBeInTheDocument();
  });

  it('words column shows the word text', async () => {
    renderWithProviders(<MatchingGame type="definition" groups={[]} onPlayAgain={() => {}} />);
    await waitFor(() => expect(screen.getByTestId('match-word-0')).toBeInTheDocument());

    // The two words should both appear somewhere in the word column
    expect(screen.getByTestId('match-word-0')).toHaveTextContent(/abate|abscond/);
    expect(screen.getByTestId('match-word-1')).toHaveTextContent(/abate|abscond/);
  });

  it('shows practice-empty when not_enough is true', async () => {
    installFetch(MATCHING_NOT_ENOUGH);
    renderWithProviders(<MatchingGame type="definition" groups={[]} onPlayAgain={() => {}} />);
    await waitFor(() => expect(screen.getByTestId('practice-empty')).toBeInTheDocument());
    expect(screen.getByTestId('practice-empty')).toHaveTextContent(/not enough/i);
  });

  it('a correct pair shows correct match-result', async () => {
    const user = userEvent.setup();
    renderWithProviders(<MatchingGame type="definition" groups={[]} onPlayAgain={() => {}} />);
    await waitFor(() => expect(screen.getByTestId('match-word-0')).toBeInTheDocument());

    // Determine which word is at position 0 by reading its text content.
    const word0Text = screen.getByTestId('match-word-0').textContent ?? '';
    // Find the meaning that matches the word at position 0.
    // meanings may be in either slot (shuffled). Check both.
    const meaning0Text = screen.getByTestId('match-meaning-0').textContent ?? '';
    // note: match-meaning-1 text also available if needed

    // Determine which meaning matches word 0
    const isAbate = word0Text.includes('abate');
    const correctMeaningText = isAbate ? 'to lessen' : 'to flee';
    const correctMeaningSlot =
      meaning0Text.includes(correctMeaningText) ? 'match-meaning-0' : 'match-meaning-1';

    // Click word 0 then its correct meaning
    await user.click(screen.getByTestId('match-word-0'));
    await user.click(screen.getByTestId(correctMeaningSlot));

    await waitFor(() => expect(screen.getByTestId('match-result')).toBeInTheDocument());
    expect(screen.getByTestId('match-result')).toHaveTextContent(/correct/i);
  });

  it('a wrong pair shows wrong match-result', async () => {
    const user = userEvent.setup();
    renderWithProviders(<MatchingGame type="definition" groups={[]} onPlayAgain={() => {}} />);
    await waitFor(() => expect(screen.getByTestId('match-word-0')).toBeInTheDocument());

    // Click word 0 then determine the WRONG meaning slot.
    const word0Text = screen.getByTestId('match-word-0').textContent ?? '';
    const meaning0Text = screen.getByTestId('match-meaning-0').textContent ?? '';

    const isAbate = word0Text.includes('abate');
    const correctMeaningText = isAbate ? 'to lessen' : 'to flee';
    // Pick the wrong slot
    const wrongMeaningSlot =
      meaning0Text.includes(correctMeaningText) ? 'match-meaning-1' : 'match-meaning-0';

    await user.click(screen.getByTestId('match-word-0'));
    await user.click(screen.getByTestId(wrongMeaningSlot));

    await waitFor(() => expect(screen.getByTestId('match-result')).toBeInTheDocument());
    expect(screen.getByTestId('match-result')).toHaveTextContent(/not a match/i);
  });
});
