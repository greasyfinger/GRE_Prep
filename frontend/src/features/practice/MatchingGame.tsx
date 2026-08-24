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
import { SectionCard, PageLayout } from '../../components/Card';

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

/** Returns inline styles for a matching tile based on its state. */
function tileStyle({
  isMatched,
  isSelected,
  isWrong,
}: {
  isMatched: boolean;
  isSelected: boolean;
  isWrong: boolean;
}): React.CSSProperties {
  let bg = 'var(--spectrum-global-color-gray-75)';
  let border = 'var(--spectrum-global-color-gray-300)';
  let color = 'var(--spectrum-global-color-gray-900)';
  let fontWeight: React.CSSProperties['fontWeight'] = 400;

  if (isMatched) {
    bg = 'var(--spectrum-global-color-green-100)';
    border = 'var(--spectrum-global-color-green-500)';
    color = 'var(--spectrum-global-color-green-900)';
    fontWeight = 600;
  } else if (isWrong) {
    bg = 'var(--spectrum-global-color-red-100)';
    border = 'var(--spectrum-global-color-red-500)';
    color = 'var(--spectrum-global-color-red-900)';
  } else if (isSelected) {
    bg = 'var(--spectrum-global-color-blue-100)';
    border = 'var(--spectrum-global-color-blue-500)';
    color = 'var(--spectrum-global-color-blue-900)';
    fontWeight = 600;
  }

  return {
    width: '100%',
    textAlign: 'left',
    padding: '10px 14px',
    borderRadius: '8px',
    border: `2px solid ${border}`,
    background: bg,
    color,
    fontWeight,
    fontSize: '0.9rem',
    lineHeight: 1.4,
    minHeight: '2.75rem',
    display: 'flex',
    alignItems: 'center',
    cursor: isMatched ? 'default' : 'pointer',
    transition: 'background 0.18s, border-color 0.18s',
    boxShadow: isSelected
      ? '0 0 0 3px var(--spectrum-global-color-blue-300)'
      : undefined,
  };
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
      <View paddingTop="size-300" paddingX="size-200">
        <PageLayout>
          <Heading level={2} UNSAFE_style={{ margin: 0 }}>
            All Matched! 🎉
          </Heading>
          <SectionCard elevated>
            <Flex direction="column" gap="size-200" alignItems="center">
              <Text
                data-testid="match-result"
                UNSAFE_style={{
                  fontSize: '1.5rem',
                  fontWeight: 700,
                  color: 'var(--spectrum-global-color-green-700)',
                }}
              >
                You matched all {pairs.length} pairs correctly!
              </Text>
              <Text UNSAFE_style={{ color: 'var(--spectrum-global-color-gray-600)' }}>
                Great memory!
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

  return (
    <View paddingTop="size-300" paddingX="size-200">
      <PageLayout>
        {/* ── Header row ──────────────────────────────────────────────── */}
        <Flex justifyContent="space-between" alignItems="center">
          <Heading level={2} UNSAFE_style={{ margin: 0 }}>
            Matching
          </Heading>
          <Text
            UNSAFE_style={{
              fontSize: '0.85rem',
              fontWeight: 600,
              color: 'var(--spectrum-global-color-gray-600)',
            }}
          >
            {matched.size} / {pairs.length} matched
          </Text>
        </Flex>

        {/* ── Instruction + status ─────────────────────────────────────── */}
        <Flex direction="column" gap="size-75">
          <Text
            UNSAFE_style={{
              fontSize: '0.85rem',
              color: selectedWord !== null || selectedMeaning !== null
                ? 'var(--spectrum-global-color-blue-700)'
                : 'var(--spectrum-global-color-gray-600)',
              fontStyle: 'italic',
            }}
          >
            {selectedWord !== null
              ? `"${pairs[selectedWord]?.word}" selected — now tap its meaning`
              : selectedMeaning !== null
              ? 'Meaning selected — now tap the matching word'
              : 'Tap a word, then tap its meaning'}
          </Text>

          {/* Recycled practice label */}
          <Text
            data-testid="generated-label"
            UNSAFE_style={{ fontSize: '0.78rem', opacity: 0.6 }}
          >
            Practice · recycled from your learned words
          </Text>
        </Flex>

        {/* ── Result feedback ──────────────────────────────────────────── */}
        {lastResult && (
          <Text
            data-testid="match-result"
            UNSAFE_style={{
              fontWeight: 600,
              color:
                lastResult === 'correct'
                  ? 'var(--spectrum-global-color-green-700)'
                  : 'var(--spectrum-global-color-red-700)',
            }}
          >
            {lastResult === 'correct' ? '✓ Correct match!' : '✗ Not a match — try again'}
          </Text>
        )}

        {/* ── Two-column matching grid ─────────────────────────────────── */}
        <SectionCard>
          <Flex gap="size-200" alignItems="start">
            {/* Left column — words */}
            <Flex direction="column" gap="size-100" flex="1 1 0" minWidth="0">
              <Text
                UNSAFE_style={{
                  fontSize: '0.7rem',
                  fontWeight: 600,
                  letterSpacing: '0.08em',
                  textTransform: 'uppercase',
                  color: 'var(--spectrum-global-color-gray-600)',
                  marginBottom: '4px',
                }}
              >
                Words
              </Text>
              {pairs.map((pair, i) => (
                <button
                  key={i}
                  type="button"
                  data-testid={`match-word-${i}`}
                  onClick={() => handleWordClick(i)}
                  disabled={matched.has(i)}
                  style={tileStyle({
                    isMatched: matched.has(i),
                    isSelected: selectedWord === i,
                    isWrong: wrongPair?.word === i,
                  })}
                >
                  {pair.word}
                </button>
              ))}
            </Flex>

            {/* Right column — meanings (shuffled) */}
            <Flex direction="column" gap="size-100" flex="1 1 0" minWidth="0">
              <Text
                UNSAFE_style={{
                  fontSize: '0.7rem',
                  fontWeight: 600,
                  letterSpacing: '0.08em',
                  textTransform: 'uppercase',
                  color: 'var(--spectrum-global-color-gray-600)',
                  marginBottom: '4px',
                }}
              >
                Meanings
              </Text>
              {meaningOrder.map((pairIndex, shuffledPos) => (
                <button
                  key={shuffledPos}
                  type="button"
                  data-testid={`match-meaning-${shuffledPos}`}
                  onClick={() => handleMeaningClick(shuffledPos)}
                  disabled={matched.has(pairIndex)}
                  style={tileStyle({
                    isMatched: matched.has(pairIndex),
                    isSelected: selectedMeaning === shuffledPos,
                    isWrong: wrongPair?.meaning === shuffledPos,
                  })}
                >
                  {pairs[pairIndex]?.match_text}
                </button>
              ))}
            </Flex>
          </Flex>
        </SectionCard>

      </PageLayout>
    </View>
  );
}
