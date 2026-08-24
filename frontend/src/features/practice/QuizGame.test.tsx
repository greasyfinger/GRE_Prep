/**
 * QuizGame tests.
 *
 * Covers:
 *   - Renders a question with 4 options.
 *   - Picking the correct option shows "Correct" and increments the score.
 *   - Picking a wrong option shows "Incorrect".
 *   - not_enough shows the practice-empty empty state.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderWithProviders } from '../../test/renderWithProviders';
import { QuizGame } from './QuizGame';

// ── fixtures ──────────────────────────────────────────────────────────────────

const QUIZ_ROUND = {
  not_enough: false,
  needed: 4,
  available: 10,
  questions: [
    {
      word: 'abate',
      slug: 'abate',
      kind: 'definition',
      prompt: 'What does "abate" mean?',
      options: ['to lessen', 'to amplify', 'to hasten', 'to confuse'],
      answer_index: 0,
      group_number: 1,
    },
    {
      word: 'abscond',
      slug: 'abscond',
      kind: 'definition',
      prompt: 'What does "abscond" mean?',
      options: ['to flee', 'to stay', 'to argue', 'to grieve'],
      answer_index: 0,
      group_number: 1,
    },
  ],
};

const QUIZ_NOT_ENOUGH = {
  not_enough: true,
  needed: 4,
  available: 2,
  questions: [],
};

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function installFetch(quizData: unknown = QUIZ_ROUND) {
  vi.stubGlobal(
    'fetch',
    vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/study/games/quiz')) return Promise.resolve(json(quizData));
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

describe('QuizGame', () => {
  it('renders a question with 4 options', async () => {
    renderWithProviders(<QuizGame type="definition" groups={[]} onPlayAgain={() => {}} />);
    await waitFor(() => expect(screen.getByTestId('quiz-question')).toBeInTheDocument());
    const options = screen.getAllByTestId('quiz-option');
    expect(options).toHaveLength(4);
  });

  it('shows the question prompt text', async () => {
    renderWithProviders(<QuizGame type="definition" groups={[]} onPlayAgain={() => {}} />);
    await waitFor(() => expect(screen.getByTestId('quiz-question')).toBeInTheDocument());
    expect(screen.getByTestId('quiz-question')).toHaveTextContent(
      'What does "abate" mean?',
    );
  });

  it('shows the score counter', async () => {
    renderWithProviders(<QuizGame type="definition" groups={[]} onPlayAgain={() => {}} />);
    await waitFor(() => expect(screen.getByTestId('quiz-score')).toBeInTheDocument());
    expect(screen.getByTestId('quiz-score')).toHaveTextContent('Score: 0');
  });

  it('picking the correct option shows correct feedback and increments score', async () => {
    const user = userEvent.setup();
    renderWithProviders(<QuizGame type="definition" groups={[]} onPlayAgain={() => {}} />);
    await waitFor(() => expect(screen.getByTestId('quiz-question')).toBeInTheDocument());

    const options = screen.getAllByTestId('quiz-option');
    // answer_index is 0 → first option ("to lessen") is correct
    await user.click(options[0]!);

    await waitFor(() => expect(screen.getByTestId('quiz-result')).toBeInTheDocument());
    expect(screen.getByTestId('quiz-result')).toHaveTextContent(/correct/i);
    expect(screen.getByTestId('quiz-score')).toHaveTextContent('Score: 1');
  });

  it('picking a wrong option shows incorrect feedback and does not increment score', async () => {
    const user = userEvent.setup();
    renderWithProviders(<QuizGame type="definition" groups={[]} onPlayAgain={() => {}} />);
    await waitFor(() => expect(screen.getByTestId('quiz-question')).toBeInTheDocument());

    const options = screen.getAllByTestId('quiz-option');
    // options[1] is "to amplify" — wrong
    await user.click(options[1]!);

    await waitFor(() => expect(screen.getByTestId('quiz-result')).toBeInTheDocument());
    expect(screen.getByTestId('quiz-result')).toHaveTextContent(/incorrect/i);
    expect(screen.getByTestId('quiz-score')).toHaveTextContent('Score: 0');
  });

  it('shows practice-empty when not_enough is true', async () => {
    installFetch(QUIZ_NOT_ENOUGH);
    renderWithProviders(<QuizGame type="definition" groups={[]} onPlayAgain={() => {}} />);
    await waitFor(() => expect(screen.getByTestId('practice-empty')).toBeInTheDocument());
    expect(screen.getByTestId('practice-empty')).toHaveTextContent(/not enough/i);
  });
});
