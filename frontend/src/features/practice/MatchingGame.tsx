/**
 * MatchingGame — two-column word ↔ meaning game.
 *
 * Left column: words (in fixed order).
 * Right column: meanings/synonyms (shuffled client-side so positions don't line up).
 *
 * Tap a word then a meaning (or vice versa) to attempt a pair.
 * Correct pair: locked green. Wrong pair: brief flash feedback.
 * When all pairs are matched, show the done screen with Play again.
 *
 * Game data is recycled from the learner's own learned words — not curated facts.
 */
import { useState, useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Button,
  Flex,
  Heading,
  ProgressCircle,
  Text,
  View,
} from '@adobe/react-spectrum';
import { fetchMatching, type GameType } from '../../api/games';

interface Props {
  type: GameType;
  groups: number[];
  onPlayAgain: () => void;
}

const MATCH_SIZE = 5;

function randomSeed() {
  return Math.floor(Math.random() * 1_000_000);
}

/** Fisher-Yates shuffle returning a new array of indices. */
function shuffleIndices(len: number, seed: number): number[] {
  const out: number[] = Array.from({ length: len }, (_, i) => i);
  let r = seed;
  const next = () => {
    r = (((r * 1664525) >>> 0) + 1013904223) >>> 0;
    return r / 0xffffffff;
  };
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(next() * (i + 1));
    const tmp = out[i] as number;
    out[i] = out[j] as number;
    out[j] = tmp;
  }
  return out;
}

export function MatchingGame({ type, groups, onPlayAgain }: Props) {
  const [seed, setSeed] = useState(randomSeed);
  const [selectedWord, setSelectedWord] = useState<number | null>(null);
  const [selectedMeaning, setSelectedMeaning] = useState<number | null>(null);
  const [matched, setMatched] = useState<Set<number>>(new Set());
  const [wrongPair, setWrongPair] = useState<{ word: number; meaning: number } | null>(null);
  const [lastResult, setLastResult] = useState<'correct' | 'wrong' | null>(null);

  const { data, isLoading, isError } = useQuery({
    queryKey: ['matching', type, groups, seed],
    queryFn: ({ signal }) =>
      fetchMatching(
        { type, groups: groups.length > 0 ? groups : undefined, size: MATCH_SIZE, seed },
        signal,
      ),
  });

  // Shuffled indices into data.pairs for the right column.
  const meaningOrder = useMemo(() => {
    if (!data?.pairs) return [] as number[];
    return shuffleIndices(data.pairs.length, seed);
  }, [data, seed]);

  function handleWordClick(i: number) {
    if (matched.has(i)) return;
    setSelectedWord(i);
    if (selectedMeaning !== null) {
      attemptPair(i, selectedMeaning);
    }
  }

  function handleMeaningClick(shuffledPos: number) {
    const pairIndex = meaningOrder[shuffledPos];
    if (pairIndex === undefined) return;
    if (matched.has(pairIndex)) return;
    setSelectedMeaning(shuffledPos);
    if (selectedWord !== null) {
      attemptPair(selectedWord, shuffledPos);
    }
  }

  function attemptPair(wordIdx: number, meaningPos: number) {
    const pairIndex = meaningOrder[meaningPos];
    if (pairIndex === undefined) return;
    const isMatch = wordIdx === pairIndex;

    if (isMatch) {
      setMatched((prev) => new Set([...prev, wordIdx]));
      setLastResult('correct');
      setSelectedWord(null);
      setSelectedMeaning(null);
      setWrongPair(null);
    } else {
      setLastResult('wrong');
      setWrongPair({ word: wordIdx, meaning: meaningPos });
      setTimeout(() => {
        setWrongPair(null);
        setLastResult(null);
        setSelectedWord(null);
        setSelectedMeaning(null);
      }, 600);
    }
  }

  function handlePlayAgain() {
    setSeed(randomSeed());
    setSelectedWord(null);
    setSelectedMeaning(null);
    setMatched(new Set());
    setWrongPair(null);
    setLastResult(null);
  }

  if (isLoading) {
    return (
      <View paddingTop="size-400">
        <Flex justifyContent="center">
          <ProgressCircle aria-label="Loading matching game…" isIndeterminate />
        </Flex>
      </View>
    );
  }

  if (isError || !data) {
    return (
      <View data-testid="practice-empty" paddingTop="size-300">
        <Text>Failed to load matching game. Please try again.</Text>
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
          Not enough learned words for this game (need {data.needed}, have {data.available}).
          Learn more words first to play.
        </Text>
        <Button variant="secondary" onPress={onPlayAgain} marginTop="size-200">
          Back
        </Button>
      </View>
    );
  }

  const pairs = data.pairs;
  const allMatched = matched.size === pairs.length;

  if (allMatched) {
    return (
      <View paddingTop="size-300">
        <Heading level={2}>All matched! 🎉</Heading>
        <Text data-testid="match-result">
          You matched all {pairs.length} pairs correctly!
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

  function wordBg(i: number): string {
    if (matched.has(i)) return 'var(--spectrum-global-color-green-400)';
    if (wrongPair?.word === i) return 'var(--spectrum-global-color-red-200)';
    if (selectedWord === i) return 'var(--spectrum-global-color-blue-200)';
    return 'var(--spectrum-global-color-gray-100)';
  }

  function meaningBg(shuffledPos: number): string {
    const pairIndex = meaningOrder[shuffledPos];
    if (pairIndex !== undefined && matched.has(pairIndex)) return 'var(--spectrum-global-color-green-400)';
    if (wrongPair?.meaning === shuffledPos) return 'var(--spectrum-global-color-red-200)';
    if (selectedMeaning === shuffledPos) return 'var(--spectrum-global-color-blue-200)';
    return 'var(--spectrum-global-color-gray-100)';
  }

  return (
    <View paddingTop="size-300">
      <Heading level={2}>Matching</Heading>

      {/* Recycled practice label */}
      <Text
        data-testid="generated-label"
        UNSAFE_style={{ fontSize: '0.8em', opacity: 0.65 }}
      >
        Practice · recycled from your learned words
      </Text>

      {lastResult && (
        <Text data-testid="match-result" marginTop="size-100">
          {lastResult === 'correct' ? '✓ Correct match!' : '✗ Not a match — try again'}
        </Text>
      )}

      <Flex gap="size-200" marginTop="size-200" wrap>
        {/* Left column — words */}
        <Flex direction="column" gap="size-100" flex="1">
          {pairs.map((pair, i) => (
            <button
              key={i}
              type="button"
              data-testid={`match-word-${i}`}
              onClick={() => handleWordClick(i)}
              disabled={matched.has(i)}
              style={{
                background: wordBg(i),
                cursor: matched.has(i) ? 'default' : 'pointer',
                fontWeight: selectedWord === i ? 700 : 400,
                minHeight: '2.5rem',
                display: 'flex',
                alignItems: 'center',
                padding: '8px 12px',
                borderRadius: '4px',
                border: '1px solid var(--spectrum-global-color-gray-300)',
                transition: 'background 0.2s',
                width: '100%',
                textAlign: 'left',
              }}
            >
              {pair.word}
            </button>
          ))}
        </Flex>

        {/* Right column — meanings (shuffled) */}
        <Flex direction="column" gap="size-100" flex="1">
          {meaningOrder.map((pairIndex, shuffledPos) => (
            <button
              key={shuffledPos}
              type="button"
              data-testid={`match-meaning-${shuffledPos}`}
              onClick={() => handleMeaningClick(shuffledPos)}
              disabled={matched.has(pairIndex)}
              style={{
                background: meaningBg(shuffledPos),
                cursor: matched.has(pairIndex) ? 'default' : 'pointer',
                fontWeight: selectedMeaning === shuffledPos ? 700 : 400,
                minHeight: '2.5rem',
                display: 'flex',
                alignItems: 'center',
                padding: '8px 12px',
                borderRadius: '4px',
                border: '1px solid var(--spectrum-global-color-gray-300)',
                transition: 'background 0.2s',
                width: '100%',
                textAlign: 'left',
              }}
            >
              {pairs[pairIndex]?.match_text}
            </button>
          ))}
        </Flex>
      </Flex>
    </View>
  );
}
