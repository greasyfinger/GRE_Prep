/**
 * QuizGame — multiple-choice quiz built from the learner's learned words.
 *
 * Renders questions one-at-a-time. The learner picks one of four options;
 * the component grades locally by comparing the chosen index to answer_index.
 * After all questions, a summary is shown with a "Play again" button.
 *
 * This game recycles the learner's own studied vocabulary for practice — it is
 * not sourced from a curated reference (data-testid="generated-label").
 */
import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Button,
  Flex,
  Heading,
  ProgressBar,
  ProgressCircle,
  Text,
  View,
} from '@adobe/react-spectrum';
import { fetchQuiz, type GameType } from '../../api/games';
import { SectionCard, PageLayout } from '../../components/Card';

interface Props {
  type: GameType;
  groups: number[];
  onPlayAgain: () => void;
}

const QUIZ_COUNT = 10;

function randomSeed() {
  return Math.floor(Math.random() * 1_000_000);
}

export function QuizGame({ type, groups, onPlayAgain }: Props) {
  const [seed, setSeed] = useState(randomSeed);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [score, setScore] = useState(0);
  const [chosenIndex, setChosenIndex] = useState<number | null>(null);
  const [done, setDone] = useState(false);

  const { data, isLoading, isError } = useQuery({
    queryKey: ['quiz', type, groups, seed],
    queryFn: ({ signal }) =>
      fetchQuiz({ type, groups: groups.length > 0 ? groups : undefined, count: QUIZ_COUNT, seed }, signal),
  });

  function handleChoice(optionIndex: number) {
    if (chosenIndex !== null) return; // already answered
    setChosenIndex(optionIndex);
    if (data && optionIndex === data.questions[currentIndex]?.answer_index) {
      setScore((s) => s + 1);
    }
  }

  function handleNext() {
    if (!data) return;
    const isLast = currentIndex >= data.questions.length - 1;
    if (isLast) {
      setDone(true);
    } else {
      setCurrentIndex((i) => i + 1);
      setChosenIndex(null);
    }
  }

  function handlePlayAgain() {
    setSeed(randomSeed());
    setCurrentIndex(0);
    setScore(0);
    setChosenIndex(null);
    setDone(false);
  }

  if (isLoading) {
    return (
      <View paddingTop="size-400">
        <Flex justifyContent="center">
          <ProgressCircle aria-label="Loading quiz…" isIndeterminate />
        </Flex>
      </View>
    );
  }

  if (isError || !data) {
    return (
      <View data-testid="practice-empty" paddingTop="size-300">
        <Text>Failed to load quiz. Please try again.</Text>
        <Button variant="secondary" onPress={onPlayAgain} marginTop="size-200">
          Back
        </Button>
      </View>
    );
  }

  if (data.not_enough) {
    return (
      <View data-testid="practice-empty" paddingTop="size-300">
        <Text>
          Not enough learned words to build a quiz (need {data.needed}, have {data.available}).
          Learn more words first to play.
        </Text>
        <Button variant="secondary" onPress={onPlayAgain} marginTop="size-200">
          Back
        </Button>
      </View>
    );
  }

  const questions = data.questions;

  if (done) {
    const pct = Math.round((score / questions.length) * 100);
    return (
      <View paddingTop="size-300" paddingX="size-200">
        <PageLayout>
          <Heading level={2} UNSAFE_style={{ margin: 0 }}>
            Quiz Complete! 🎉
          </Heading>
          <SectionCard elevated>
            <Flex direction="column" gap="size-200" alignItems="center">
              <Text
                data-testid="quiz-score"
                UNSAFE_style={{ fontSize: '2rem', fontWeight: 700 }}
              >
                {score} / {questions.length}
              </Text>
              <ProgressBar
                aria-label="Final score"
                value={pct}
                UNSAFE_style={{ width: '100%', maxWidth: '320px' }}
              />
              <Text UNSAFE_style={{ color: 'var(--spectrum-global-color-gray-600)' }}>
                {pct >= 80
                  ? 'Excellent work!'
                  : pct >= 50
                  ? 'Good effort — keep practicing!'
                  : 'Keep learning and try again!'}
              </Text>
            </Flex>
          </SectionCard>
          <Flex gap="size-150">
            <Button variant="cta" onPress={handlePlayAgain}>
              Play again
            </Button>
            <Button variant="secondary" onPress={onPlayAgain}>
              Back to setup
            </Button>
          </Flex>
        </PageLayout>
      </View>
    );
  }

  const question = questions[currentIndex];
  if (!question) return null;

  const isAnswered = chosenIndex !== null;
  const isCorrect = isAnswered && chosenIndex === question.answer_index;

  return (
    <View paddingTop="size-300" paddingX="size-200">
      <PageLayout>
        {/* ── Progress row ─────────────────────────────────────────────── */}
        <Flex direction="column" gap="size-100">
          <Flex justifyContent="space-between" alignItems="center">
            <Text
              data-testid="quiz-score"
              UNSAFE_style={{
                fontSize: '0.85rem',
                color: 'var(--spectrum-global-color-gray-700)',
              }}
            >
              Score: {score} / {questions.length}
            </Text>
            <Text
              UNSAFE_style={{
                fontSize: '0.85rem',
                color: 'var(--spectrum-global-color-gray-600)',
              }}
            >
              {currentIndex + 1} / {questions.length}
            </Text>
          </Flex>
          <ProgressBar
            aria-label={`Question ${currentIndex + 1} of ${questions.length}`}
            value={((currentIndex) / questions.length) * 100}
            UNSAFE_style={{ width: '100%' }}
          />
        </Flex>

        {/* ── Question card ─────────────────────────────────────────────── */}
        <SectionCard>
          <Flex direction="column" gap="size-200">
            <Heading level={3} data-testid="quiz-question" UNSAFE_style={{ margin: 0 }}>
              {question.kind === 'synonym'
                ? `Which is a synonym of "${question.word}"?`
                : `What does "${question.word}" mean?`}
            </Heading>

            {/* Recycled practice label — not sourced from a curated reference */}
            <Text
              data-testid="generated-label"
              UNSAFE_style={{ fontSize: '0.78rem', opacity: 0.6 }}
            >
              Practice · recycled from your learned words
            </Text>

            {/* ── Options ─────────────────────────────────────────────────── */}
            <Flex direction="column" gap="size-100">
              {question.options.map((option, i) => {
                const isThisCorrect = i === question.answer_index;
                const isThisChosen = i === chosenIndex;

                // After answering: correct answer → green; chosen wrong → red
                let borderColor = 'var(--spectrum-global-color-gray-300)';
                let bgColor = 'transparent';
                let textColor = 'var(--spectrum-global-color-gray-900)';

                if (isAnswered) {
                  if (isThisCorrect) {
                    borderColor = 'var(--spectrum-global-color-green-500)';
                    bgColor = 'var(--spectrum-global-color-green-100)';
                    textColor = 'var(--spectrum-global-color-green-900)';
                  } else if (isThisChosen) {
                    borderColor = 'var(--spectrum-global-color-red-500)';
                    bgColor = 'var(--spectrum-global-color-red-100)';
                    textColor = 'var(--spectrum-global-color-red-900)';
                  }
                }

                return (
                  <button
                    key={i}
                    type="button"
                    data-testid="quiz-option"
                    onClick={() => handleChoice(i)}
                    disabled={isAnswered}
                    style={{
                      width: '100%',
                      textAlign: 'left',
                      padding: '12px 16px',
                      borderRadius: '6px',
                      border: `2px solid ${borderColor}`,
                      background: bgColor,
                      color: textColor,
                      fontWeight: isAnswered && isThisCorrect ? 600 : 400,
                      fontSize: '0.95rem',
                      cursor: isAnswered ? 'default' : 'pointer',
                      transition: 'background 0.15s, border-color 0.15s',
                      lineHeight: 1.4,
                    }}
                  >
                    {option}
                  </button>
                );
              })}
            </Flex>

            {/* ── Result + Next ────────────────────────────────────────────── */}
            {isAnswered && (
              <Flex direction="column" gap="size-100">
                <Text
                  data-testid="quiz-result"
                  UNSAFE_style={{
                    fontWeight: 600,
                    color: isCorrect
                      ? 'var(--spectrum-global-color-green-700)'
                      : 'var(--spectrum-global-color-red-700)',
                  }}
                >
                  {isCorrect
                    ? '✓ Correct!'
                    : `✗ Incorrect — the answer was: ${question.options[question.answer_index]}`}
                </Text>
                <View>
                  <Button variant="primary" onPress={handleNext}>
                    {currentIndex < questions.length - 1 ? 'Next' : 'See results'}
                  </Button>
                </View>
              </Flex>
            )}
          </Flex>
        </SectionCard>

      </PageLayout>
    </View>
  );
}
