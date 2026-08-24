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
  ProgressCircle,
  Text,
  View,
} from '@adobe/react-spectrum';
import { fetchQuiz, type GameType } from '../../api/games';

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
    return (
      <View paddingTop="size-300">
        <Heading level={2}>Quiz complete!</Heading>
        <Text data-testid="quiz-score">
          Score: {score} / {questions.length}
        </Text>
        <Flex gap="size-150" marginTop="size-300">
          <Button variant="cta" onPress={handlePlayAgain}>
            Play again
          </Button>
          <Button variant="secondary" onPress={onPlayAgain}>
            Back to setup
          </Button>
        </Flex>
      </View>
    );
  }

  const question = questions[currentIndex];
  if (!question) return null;

  const isAnswered = chosenIndex !== null;
  const isCorrect = isAnswered && chosenIndex === question.answer_index;

  return (
    <View paddingTop="size-300" maxWidth="size-6000">
      <Flex justifyContent="space-between" alignItems="center" marginBottom="size-100">
        <Text data-testid="quiz-score">
          Score: {score} / {questions.length}
        </Text>
        <Text>
          {currentIndex + 1} / {questions.length}
        </Text>
      </Flex>

      <Heading level={3} data-testid="quiz-question" marginTop="size-200">
        {question.kind === 'synonym'
          ? `Which is a synonym of "${question.word}"?`
          : `What does "${question.word}" mean?`}
      </Heading>

      {/* Recycled practice label — not sourced from a curated reference */}
      <Text
        data-testid="generated-label"
        UNSAFE_style={{ fontSize: '0.8em', opacity: 0.65 }}
      >
        Practice · recycled from your learned words
      </Text>

      <Flex direction="column" gap="size-150" marginTop="size-200">
        {question.options.map((option, i) => {
          let variant: 'primary' | 'secondary' | 'cta' = 'secondary';
          if (isAnswered) {
            if (i === question.answer_index) variant = 'cta';
          }
          return (
            <Button
              key={i}
              data-testid="quiz-option"
              variant={variant}
              onPress={() => handleChoice(i)}
              isDisabled={isAnswered}
              UNSAFE_style={{
                textAlign: 'left',
                justifyContent: 'flex-start',
                ...(isAnswered && i === question.answer_index
                  ? { outline: '2px solid var(--spectrum-global-color-green-500)' }
                  : {}),
                ...(isAnswered && i === chosenIndex && i !== question.answer_index
                  ? { outline: '2px solid var(--spectrum-global-color-red-500)' }
                  : {}),
              }}
            >
              {option}
            </Button>
          );
        })}
      </Flex>

      {isAnswered && (
        <View marginTop="size-200">
          <Text data-testid="quiz-result">
            {isCorrect ? '✓ Correct!' : `✗ Incorrect — the answer was: ${question.options[question.answer_index]}`}
          </Text>
          <Button variant="primary" onPress={handleNext} marginTop="size-150">
            {currentIndex < questions.length - 1 ? 'Next' : 'See results'}
          </Button>
        </View>
      )}
    </View>
  );
}
