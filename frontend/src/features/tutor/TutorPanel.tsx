/**
 * Tutor panel — grounded multi-turn CHAT + interactive Quiz (P4-007 / W3).
 *
 * PRIMARY: a scrollable chat conversation.  The learner types freely or picks
 * a quick-prompt chip.  Each message round-trips to POST /tutor/{slug}/chat
 * with the full running history; the assistant reply is appended inline.
 *
 * QUIZ: a separate "Quiz me" affordance that calls POST /tutor/{slug} with
 * action:'quiz', then renders the question + selectable options.  Selecting
 * an option reveals correct / incorrect (graded client-side against
 * answer_index) and offers a "Try another" re-fetch.
 *
 * Generated content is clearly labeled "Generated" throughout; chat replies
 * are pedagogy, not sourced facts.  available=false from either endpoint shows
 * a subtle inline note without wiping history or blocking study.
 */
import { useRef, useState, useEffect } from 'react';
import {
  Badge,
  Button,
  Content,
  Flex,
  Heading,
  InlineAlert,
  ProgressCircle,
  Text,
  View,
} from '@adobe/react-spectrum';
import { askTutor, sendChat, type TutorResponse } from '../../api/tutor';
import type { ChatMessage } from '../../api/tutor';

// ─── types ────────────────────────────────────────────────────────────────────

interface UIMessage {
  role: 'user' | 'assistant';
  content: string;
}

interface QuizState {
  status: 'idle' | 'loading' | 'ready' | 'answered' | 'error';
  question?: string;
  options?: string[];
  answerIndex?: number;
  selectedIndex?: number | null;
  errorMsg?: string;
}

// ─── quick-prompt chips ───────────────────────────────────────────────────────

const CHIPS: { label: string; text: string }[] = [
  { label: 'Explain simply', text: 'Explain this word simply.' },
  { label: 'Give an example', text: 'Give me an example sentence.' },
  { label: 'Etymology', text: 'What is the etymology of this word?' },
  { label: 'A memory hook', text: 'Give me a memory hook or mnemonic.' },
];

// ─── component ────────────────────────────────────────────────────────────────

export function TutorPanel({ slug }: { slug: string }) {
  const [messages, setMessages] = useState<UIMessage[]>([]);
  const [input, setInput] = useState('');
  const [thinking, setThinking] = useState(false);
  const [unavailable, setUnavailable] = useState(false);
  const [quiz, setQuiz] = useState<QuizState>({ status: 'idle' });
  const [tab, setTab] = useState<'chat' | 'quiz'>('chat');

  const bottomRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  // Auto-scroll to the latest message.
  // Guard: scrollIntoView may be absent in test environments (jsdom).
  useEffect(() => {
    bottomRef.current?.scrollIntoView?.({ behavior: 'smooth' });
  }, [messages, thinking]);

  // ── chat send ──────────────────────────────────────────────────────────────

  async function sendMessage(text: string) {
    const trimmed = text.trim();
    if (!trimmed || thinking) return;

    const userMsg: UIMessage = { role: 'user', content: trimmed };
    const next = [...messages, userMsg];
    setMessages(next);
    setInput('');
    setUnavailable(false);
    setThinking(true);

    try {
      const history: ChatMessage[] = next.map((m) => ({
        role: m.role,
        content: m.content,
      }));
      const res = await sendChat(slug, history);
      if (res.available && res.reply) {
        setMessages((prev) => [...prev, { role: 'assistant', content: res.reply }]);
      } else {
        setUnavailable(true);
      }
    } catch {
      setUnavailable(true);
    } finally {
      setThinking(false);
      inputRef.current?.focus();
    }
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      void sendMessage(input);
    }
  }

  // ── quiz ───────────────────────────────────────────────────────────────────

  async function startQuiz() {
    setQuiz({ status: 'loading' });
    try {
      const res: TutorResponse = await askTutor(slug, 'quiz');
      if (!res.available || !res.response) {
        setQuiz({ status: 'error', errorMsg: res.error ?? 'Quiz unavailable.' });
        return;
      }
      const r = res.response as Record<string, unknown>;
      const question = String(r.question ?? '');
      const options = Array.isArray(r.options) ? (r.options as string[]) : [];
      const answerIndex = typeof r.answer_index === 'number' ? r.answer_index : 0;
      setQuiz({ status: 'ready', question, options, answerIndex, selectedIndex: null });
    } catch {
      setQuiz({ status: 'error', errorMsg: 'Could not load quiz.' });
    }
  }

  function selectOption(idx: number) {
    setQuiz((prev) => ({ ...prev, status: 'answered', selectedIndex: idx }));
  }

  // ─── render ─────────────────────────────────────────────────────────────────

  return (
    <View
      data-testid="tutor-panel"
      borderWidth="thin"
      borderColor="dark"
      borderRadius="medium"
      padding="size-200"
      marginTop="size-300"
    >
      <Heading level={3}>Tutor</Heading>

      {/* Tab bar */}
      <Flex gap="size-100" marginBottom="size-200">
        <Button
          variant={tab === 'chat' ? 'accent' : 'secondary'}
          onPress={() => setTab('chat')}
          data-testid="tab-chat"
        >
          Chat
        </Button>
        <Button
          variant={tab === 'quiz' ? 'accent' : 'secondary'}
          onPress={() => {
            setTab('quiz');
            if (quiz.status === 'idle') void startQuiz();
          }}
          data-testid="quiz-start"
        >
          Quiz me
        </Button>
      </Flex>

      {/* ── CHAT TAB ── */}
      {tab === 'chat' && (
        <View>
          {/* Empty-state hint: plain text, NOT a bordered box (so it doesn't
              read as a second input field). */}
          {messages.length === 0 && !thinking && (
            <Text
              UNSAFE_style={{
                color: 'var(--spectrum-global-color-gray-600)',
                fontSize: '0.85rem',
              }}
            >
              Ask a question below, or tap a prompt to start.
            </Text>
          )}

          {/* Message list — only shown once there's a conversation */}
          {(messages.length > 0 || thinking) && (
            <View
              borderWidth="thin"
              borderColor="light"
              borderRadius="small"
              padding="size-150"
              UNSAFE_style={{
                minHeight: '160px',
                maxHeight: '340px',
                overflowY: 'auto',
                background: 'var(--spectrum-alias-background-color-default, #fff)',
              }}
              aria-label="Chat history"
              aria-live="polite"
            >
            {messages.map((m, i) => (
              <View
                key={i}
                data-testid="chat-message"
                marginBottom="size-100"
                UNSAFE_style={{ display: 'flex', flexDirection: 'column' }}
              >
                {m.role === 'user' ? (
                  <Text
                    UNSAFE_style={{
                      alignSelf: 'flex-end',
                      background: 'var(--spectrum-global-color-blue-200)',
                      borderRadius: '12px',
                      padding: '6px 12px',
                      maxWidth: '80%',
                    }}
                  >
                    {m.content}
                  </Text>
                ) : (
                  <View UNSAFE_style={{ maxWidth: '90%' }}>
                    <Flex gap="size-75" alignItems="center" marginBottom="size-50">
                      <Badge variant="purple" aria-label="Generated content" data-testid="tutor-generated-label">
                        Generated
                      </Badge>
                    </Flex>
                    <Text>{m.content}</Text>
                  </View>
                )}
              </View>
            ))}
            {thinking && (
              <Flex alignItems="center" gap="size-100" data-testid="tutor-loading">
                <ProgressCircle aria-label="Tutor is thinking" isIndeterminate size="S" />
                <Text UNSAFE_style={{ color: 'var(--spectrum-global-color-gray-600)' }}>
                  Thinking…
                </Text>
              </Flex>
            )}
            <div ref={bottomRef} />
            </View>
          )}

          {/* Unavailability note — stays visible, does not wipe history */}
          {unavailable && (
            <InlineAlert
              variant="notice"
              data-testid="tutor-unavailable"
              marginTop="size-150"
            >
              <Heading>Tutor unavailable</Heading>
              <Content>
                Tutor is unavailable right now. Your conversation history is intact — try
                again or continue reviewing.
              </Content>
            </InlineAlert>
          )}

          {/* Quick-prompt chips */}
          <Flex gap="size-100" wrap marginTop="size-150" marginBottom="size-100">
            {CHIPS.map((chip) => (
              <Button
                key={chip.label}
                variant="secondary"
                onPress={() => void sendMessage(chip.text)}
                isDisabled={thinking}
                data-testid={`chip-${chip.label.toLowerCase().replace(/\s+/g, '-')}`}
              >
                {chip.label}
              </Button>
            ))}
          </Flex>

          {/* Input row */}
          <Flex gap="size-100" marginTop="size-100" alignItems="center">
            <input
              ref={inputRef}
              data-testid="chat-input"
              aria-label="Ask the tutor"
              placeholder="Ask anything about this word…"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              disabled={thinking}
              style={{
                flex: 1,
                padding: '8px 12px',
                borderRadius: '8px',
                border: '1px solid var(--spectrum-global-color-gray-400, #aaa)',
                fontSize: '0.9375rem',
                outline: 'none',
              }}
            />
            <Button
              variant="accent"
              onPress={() => void sendMessage(input)}
              isDisabled={thinking || !input.trim()}
              data-testid="chat-send"
              aria-label="Send message"
            >
              Send
            </Button>
          </Flex>
        </View>
      )}

      {/* ── QUIZ TAB ── */}
      {tab === 'quiz' && (
        <View data-testid="quiz-panel">
          {quiz.status === 'loading' && (
            <Flex alignItems="center" gap="size-100" data-testid="tutor-loading">
              <ProgressCircle aria-label="Loading quiz" isIndeterminate size="S" />
              <Text>Loading quiz…</Text>
            </Flex>
          )}

          {quiz.status === 'error' && (
            <InlineAlert variant="notice" data-testid="tutor-unavailable">
              <Heading>Quiz unavailable</Heading>
              <Content>{quiz.errorMsg}</Content>
            </InlineAlert>
          )}

          {(quiz.status === 'ready' || quiz.status === 'answered') && (
            <View>
              <Flex gap="size-75" alignItems="center" marginBottom="size-100">
                <Badge variant="purple" aria-label="Generated content" data-testid="tutor-generated-label">
                  Generated
                </Badge>
              </Flex>

              <Content marginBottom="size-150">
                <strong>{quiz.question}</strong>
              </Content>

              <Flex direction="column" gap="size-100">
                {(quiz.options ?? []).map((opt, i) => {
                  const isSelected = quiz.selectedIndex === i;
                  const isCorrect = i === quiz.answerIndex;
                  const answered = quiz.status === 'answered';

                  let variant: 'accent' | 'secondary' | 'primary' = 'secondary';
                  if (answered && isCorrect) variant = 'accent';
                  else if (answered && isSelected && !isCorrect) variant = 'primary';

                  return (
                    <Button
                      key={i}
                      data-testid="quiz-option"
                      variant={variant}
                      onPress={() => selectOption(i)}
                      isDisabled={answered}
                      aria-pressed={isSelected}
                    >
                      {opt}
                      {answered && isCorrect ? ' ✓' : ''}
                      {answered && isSelected && !isCorrect ? ' ✗' : ''}
                    </Button>
                  );
                })}
              </Flex>

              {quiz.status === 'answered' && (
                <View data-testid="quiz-result" marginTop="size-150">
                  {quiz.selectedIndex === quiz.answerIndex ? (
                    <InlineAlert variant="positive">
                      <Heading>Correct! 🎉</Heading>
                    </InlineAlert>
                  ) : (
                    <InlineAlert variant="negative">
                      <Heading>Incorrect</Heading>
                      <Content>
                        The right answer is &ldquo;{quiz.options?.[quiz.answerIndex ?? 0]}&rdquo;.
                      </Content>
                    </InlineAlert>
                  )}
                  <View marginTop="size-100">
                    <Button
                      variant="secondary"
                      onPress={() => void startQuiz()}
                      data-testid="quiz-try-another"
                    >
                      Try another
                    </Button>
                  </View>
                </View>
              )}
            </View>
          )}
        </View>
      )}
    </View>
  );
}
