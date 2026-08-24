/**
 * TutorPanel tests — grounded multi-turn chat + interactive quiz (W3).
 *
 * Mocks fetch exactly as other tests in this codebase do: vi.stubGlobal('fetch').
 *
 * Covered:
 *  - Chat: sending a message posts to /tutor/{slug}/chat with the message array
 *    and renders the assistant reply.
 *  - Chat: available=false shows the graceful note WITHOUT wiping history.
 *  - Chat: a quick-prompt chip sends its canonical text.
 *  - Quiz: options are rendered and selectable; selecting the WRONG option
 *    reveals "Incorrect"; selecting the CORRECT option reveals "Correct".
 */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderWithProviders } from '../../test/renderWithProviders';
import { TutorPanel } from './TutorPanel';

// ─── helpers ──────────────────────────────────────────────────────────────────

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

const CHAT_REPLY = { available: true, reply: 'Abate means to diminish or reduce.' };
const CHAT_UNAVAILABLE = { available: false, reply: '' };

const QUIZ_RESPONSE = {
  action: 'quiz',
  available: true,
  cached: false,
  response: {
    content_type: 'generated',
    question: 'Which sentence uses "abate" correctly?',
    options: [
      'The storm abated by morning.',         // index 0 — correct
      'She abated the birthday cake.',        // index 1
      'He abated his new shoes quickly.',     // index 2
    ],
    answer_index: 0,
    meta: { model: 'fake', prompt_version: 'p1', schema_version: 's1', source_hashes: [] },
    citations: [],
  },
  error: null,
};

// A fetch stub that handles both /chat and /tutor/{slug} (quiz) routes.
function stubFetch(opts: {
  chatBody?: unknown;
  quizBody?: unknown;
  neverResolve?: boolean;
}) {
  vi.stubGlobal(
    'fetch',
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      if (opts.neverResolve) return new Promise<Response>(() => {});
      const url = String(input);
      if (url.includes('/chat')) {
        // echo back the request body so we can inspect it in tests
        const _body = init?.body ? (JSON.parse(init.body as string) as unknown) : undefined;
        void _body; // used implicitly via captured variable below
        return Promise.resolve(jsonResponse(opts.chatBody ?? CHAT_REPLY));
      }
      if (url.includes('/tutor/')) {
        return Promise.resolve(jsonResponse(opts.quizBody ?? QUIZ_RESPONSE));
      }
      return Promise.resolve(jsonResponse({}, 404));
    }),
  );
}

// ─── tests ────────────────────────────────────────────────────────────────────

describe('TutorPanel', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  // ── Chat ────────────────────────────────────────────────────────────────────

  it('sends a chat message to /tutor/{slug}/chat and renders the reply', async () => {
    const user = userEvent.setup();

    let capturedBody: unknown;
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.includes('/chat')) {
          capturedBody = JSON.parse(init?.body as string);
          return Promise.resolve(jsonResponse(CHAT_REPLY));
        }
        return Promise.resolve(jsonResponse({}, 404));
      }),
    );

    renderWithProviders(<TutorPanel slug="abate" />);

    // Tab is already on Chat by default
    const chatInput = screen.getByTestId('chat-input');
    await user.type(chatInput, 'What does abate mean?');
    await user.click(screen.getByTestId('chat-send'));

    // The reply appears in the message list
    await waitFor(() =>
      expect(screen.getByText(/Abate means to diminish or reduce/)).toBeInTheDocument(),
    );

    // The request body contained the user message
    expect(capturedBody).toMatchObject({
      messages: expect.arrayContaining([
        expect.objectContaining({ role: 'user', content: 'What does abate mean?' }),
      ]),
    });

    // Generated label is present on the assistant reply
    expect(screen.getAllByTestId('tutor-generated-label').length).toBeGreaterThan(0);

    // Both user and assistant messages are in the DOM
    const chatMessages = screen.getAllByTestId('chat-message');
    expect(chatMessages.length).toBeGreaterThanOrEqual(2);
  });

  it('shows graceful unavailable note when available=false and keeps history', async () => {
    const user = userEvent.setup();

    // First message resolves fine; second returns unavailable
    let callCount = 0;
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/chat')) {
          callCount++;
          if (callCount === 1) return Promise.resolve(jsonResponse(CHAT_REPLY));
          return Promise.resolve(jsonResponse(CHAT_UNAVAILABLE));
        }
        return Promise.resolve(jsonResponse({}, 404));
      }),
    );

    renderWithProviders(<TutorPanel slug="abate" />);

    // First message — succeeds
    await user.type(screen.getByTestId('chat-input'), 'What does abate mean?');
    await user.click(screen.getByTestId('chat-send'));
    await waitFor(() =>
      expect(screen.getByText(/Abate means to diminish or reduce/)).toBeInTheDocument(),
    );

    // Second message — unavailable
    await user.type(screen.getByTestId('chat-input'), 'Give me an example.');
    await user.click(screen.getByTestId('chat-send'));

    // Graceful note shown
    await waitFor(() =>
      expect(screen.getByTestId('tutor-unavailable')).toBeInTheDocument(),
    );
    expect(screen.getByText(/Tutor is unavailable right now/)).toBeInTheDocument();

    // History preserved: first reply + both user messages still visible
    expect(screen.getByText(/Abate means to diminish or reduce/)).toBeInTheDocument();
    const allMessages = screen.getAllByTestId('chat-message');
    expect(allMessages.length).toBeGreaterThanOrEqual(3); // 2 user + 1 assistant
  });

  it('quick-prompt chip sends its canonical text', async () => {
    const user = userEvent.setup();

    let capturedMessages: unknown[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.includes('/chat')) {
          const body = JSON.parse(init?.body as string) as { messages: unknown[] };
          capturedMessages = body.messages;
          return Promise.resolve(jsonResponse(CHAT_REPLY));
        }
        return Promise.resolve(jsonResponse({}, 404));
      }),
    );

    renderWithProviders(<TutorPanel slug="abate" />);

    // Click the "Explain simply" chip
    await user.click(screen.getByTestId('chip-explain-simply'));

    await waitFor(() =>
      expect(screen.getByText(/Abate means to diminish or reduce/)).toBeInTheDocument(),
    );

    // The request contained the chip's canonical text
    expect(capturedMessages).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ role: 'user', content: 'Explain this word simply.' }),
      ]),
    );
  });

  it('shows a loading/thinking state while awaiting a chat reply', async () => {
    const user = userEvent.setup();
    vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>(() => {})));

    renderWithProviders(<TutorPanel slug="abate" />);
    await user.type(screen.getByTestId('chat-input'), 'Hello');
    await user.click(screen.getByTestId('chat-send'));

    await waitFor(() =>
      expect(screen.getByTestId('tutor-loading')).toBeInTheDocument(),
    );
  });

  // ── Quiz ────────────────────────────────────────────────────────────────────

  it('quiz renders selectable options and correct answer is revealed', async () => {
    const user = userEvent.setup();
    stubFetch({ quizBody: QUIZ_RESPONSE });

    renderWithProviders(<TutorPanel slug="abate" />);

    // Click "Quiz me" tab
    await user.click(screen.getByTestId('quiz-start'));

    // Options rendered
    await waitFor(() => {
      const opts = screen.getAllByTestId('quiz-option');
      expect(opts.length).toBe(3);
    });

    // Select the CORRECT option (index 0 — "The storm abated by morning.")
    const opts = screen.getAllByTestId('quiz-option');
    await user.click(opts[0]!);

    // Result shown
    await waitFor(() =>
      expect(screen.getByTestId('quiz-result')).toBeInTheDocument(),
    );
    expect(screen.getByText(/Correct/)).toBeInTheDocument();
  });

  it('quiz reveals incorrect when wrong option selected and shows right answer', async () => {
    const user = userEvent.setup();
    stubFetch({ quizBody: QUIZ_RESPONSE });

    renderWithProviders(<TutorPanel slug="abate" />);

    await user.click(screen.getByTestId('quiz-start'));
    await waitFor(() => {
      expect(screen.getAllByTestId('quiz-option').length).toBe(3);
    });

    // Select a WRONG option (index 1)
    const opts = screen.getAllByTestId('quiz-option');
    await user.click(opts[1]!);

    await waitFor(() =>
      expect(screen.getByTestId('quiz-result')).toBeInTheDocument(),
    );
    expect(screen.getByText(/Incorrect/)).toBeInTheDocument();
    // The correct answer text appears in the result message
    const result = screen.getByTestId('quiz-result');
    expect(result.textContent).toContain('The storm abated by morning');
  });

  it('quiz "Try another" re-fetches a new question', async () => {
    const user = userEvent.setup();
    let quizCallCount = 0;
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/tutor/') && !url.includes('/chat')) {
          quizCallCount++;
          return Promise.resolve(jsonResponse(QUIZ_RESPONSE));
        }
        return Promise.resolve(jsonResponse({}, 404));
      }),
    );

    renderWithProviders(<TutorPanel slug="abate" />);
    await user.click(screen.getByTestId('quiz-start'));

    await waitFor(() => screen.getAllByTestId('quiz-option').length > 0);

    const opts = screen.getAllByTestId('quiz-option');
    await user.click(opts[0]!);

    await waitFor(() => screen.getByTestId('quiz-try-another'));
    await user.click(screen.getByTestId('quiz-try-another'));

    // A second quiz call was made
    await waitFor(() => expect(quizCallCount).toBeGreaterThanOrEqual(2));
  });

  it('quiz shows unavailable note when backend returns available=false', async () => {
    const user = userEvent.setup();
    stubFetch({
      quizBody: {
        action: 'quiz',
        available: false,
        cached: false,
        response: null,
        error: 'Quiz generation failed.',
      },
    });

    renderWithProviders(<TutorPanel slug="abate" />);
    await user.click(screen.getByTestId('quiz-start'));

    await waitFor(() =>
      expect(screen.getByTestId('tutor-unavailable')).toBeInTheDocument(),
    );
  });
});
