/**
 * Practice games setup screen.
 *
 * Lets the learner pick a game (Quiz / Matching), a type filter
 * (definition / synonym / both), and an optional group subset before
 * launching the game.
 */
import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Button,
  Flex,
  Heading,
  ProgressCircle,
  Text,
  ToggleButton,
  View,
} from '@adobe/react-spectrum';
import { fetchGameOptions, type GameType } from '../../api/games';
import { QuizGame } from './QuizGame';
import { MatchingGame } from './MatchingGame';
import { SectionCard } from '../../components/Card';

type GameKind = 'quiz' | 'matching';

interface GameState {
  kind: GameKind;
  type: GameType;
  groups: number[];
}

// Minimum eligible words required to start each game type.
const MIN_ELIGIBLE: Record<GameKind, number> = { quiz: 4, matching: 2 };

/** Small uppercase field label, muted — used for section headings in the form. */
function FieldLabel({ children }: { children: React.ReactNode }) {
  return (
    <Text
      UNSAFE_style={{
        fontSize: '0.7rem',
        fontWeight: 600,
        letterSpacing: '0.08em',
        textTransform: 'uppercase',
        color: 'var(--spectrum-global-color-gray-700)',
      }}
    >
      {children}
    </Text>
  );
}

export function PracticePage() {
  const [gameKind, setGameKind] = useState<GameKind>('quiz');
  const [gameType, setGameType] = useState<GameType>('definition');
  const [selectedGroups, setSelectedGroups] = useState<number[]>([]);
  const [activeGame, setActiveGame] = useState<GameState | null>(null);

  const { data: options, isPending } = useQuery({
    queryKey: ['game-options', gameType],
    queryFn: ({ signal }) => fetchGameOptions(gameType, signal),
  });

  // When type changes, clear the group selection so stale groups are not kept.
  function handleTypeChange(t: GameType) {
    setGameType(t);
    setSelectedGroups([]);
  }

  function handleStart() {
    if (!options) return;
    setActiveGame({ kind: gameKind, type: gameType, groups: selectedGroups });
  }

  function handlePlayAgain() {
    setActiveGame(null);
  }

  function toggleGroup(groupNum: number) {
    setSelectedGroups((prev) =>
      prev.includes(groupNum) ? prev.filter((g) => g !== groupNum) : [...prev, groupNum],
    );
  }

  if (activeGame) {
    if (activeGame.kind === 'quiz') {
      return (
        <QuizGame
          type={activeGame.type}
          groups={activeGame.groups}
          onPlayAgain={handlePlayAgain}
        />
      );
    }
    return (
      <MatchingGame
        type={activeGame.type}
        groups={activeGame.groups}
        onPlayAgain={handlePlayAgain}
      />
    );
  }

  const totalEligible = options?.total_eligible ?? 0;
  const minNeeded = MIN_ELIGIBLE[gameKind];
  const notEnough = totalEligible < minNeeded;

  return (
    <View data-testid="practice-page" paddingTop="size-400" paddingX="size-200">
      <Flex direction="column" gap="size-300" maxWidth="size-6000" marginX="auto">
        {/* Page title */}
        <Heading level={2} UNSAFE_style={{ margin: 0 }}>
          Practice
        </Heading>

        <SectionCard>
          <Flex direction="column" gap="size-300">

            {/* ── Game selector ─────────────────────────────────────────── */}
            <Flex direction="column" gap="size-100">
              <FieldLabel>Game</FieldLabel>
              <Flex gap="size-100" wrap>
                <ToggleButton
                  data-testid="game-quiz"
                  isSelected={gameKind === 'quiz'}
                  onPress={() => setGameKind('quiz')}
                  UNSAFE_style={
                    gameKind === 'quiz'
                      ? {
                          backgroundColor: 'var(--spectrum-global-color-blue-400)',
                          color: 'var(--spectrum-global-color-gray-50)',
                          borderColor: 'var(--spectrum-global-color-blue-500)',
                          fontWeight: 600,
                        }
                      : {}
                  }
                >
                  Quiz
                </ToggleButton>
                <ToggleButton
                  data-testid="game-matching"
                  isSelected={gameKind === 'matching'}
                  onPress={() => setGameKind('matching')}
                  UNSAFE_style={
                    gameKind === 'matching'
                      ? {
                          backgroundColor: 'var(--spectrum-global-color-blue-400)',
                          color: 'var(--spectrum-global-color-gray-50)',
                          borderColor: 'var(--spectrum-global-color-blue-500)',
                          fontWeight: 600,
                        }
                      : {}
                  }
                >
                  Matching
                </ToggleButton>
              </Flex>
            </Flex>

            {/* ── Type selector ───────────────────────────────────────────── */}
            <Flex direction="column" gap="size-100">
              <FieldLabel>Type</FieldLabel>
              <Flex gap="size-100" wrap>
                {(
                  [
                    { val: 'definition', label: 'Definition' },
                    { val: 'synonym', label: 'Synonym' },
                    { val: 'both', label: 'Both' },
                  ] as const
                ).map(({ val, label }) => (
                  <ToggleButton
                    key={val}
                    data-testid={`type-${val}`}
                    isSelected={gameType === val}
                    onPress={() => handleTypeChange(val)}
                    UNSAFE_style={
                      gameType === val
                        ? {
                            backgroundColor: 'var(--spectrum-global-color-blue-400)',
                            color: 'var(--spectrum-global-color-gray-50)',
                            borderColor: 'var(--spectrum-global-color-blue-500)',
                            fontWeight: 600,
                          }
                        : {}
                    }
                  >
                    {label}
                  </ToggleButton>
                ))}
              </Flex>
            </Flex>

            {/* ── Group selector — chip style ─────────────────────────────── */}
            <Flex direction="column" gap="size-100">
              <FieldLabel>
                Groups{' '}
                <Text
                  UNSAFE_style={{
                    textTransform: 'none',
                    letterSpacing: 0,
                    fontWeight: 400,
                    fontSize: '0.75rem',
                    color: 'var(--spectrum-global-color-gray-600)',
                  }}
                >
                  (empty = all)
                </Text>
              </FieldLabel>

              {isPending ? (
                <ProgressCircle aria-label="Loading groups…" isIndeterminate size="S" />
              ) : options && options.groups.length > 0 ? (
                <Flex gap="size-100" wrap>
                  {options.groups.map((g) => {
                    const isSelected = selectedGroups.includes(g.group_number);
                    return (
                      <ToggleButton
                        key={g.group_number}
                        data-testid={`group-option-${g.group_number}`}
                        isSelected={isSelected}
                        onPress={() => toggleGroup(g.group_number)}
                        UNSAFE_style={
                          isSelected
                            ? {
                                backgroundColor: 'var(--spectrum-global-color-blue-400)',
                                color: 'var(--spectrum-global-color-gray-50)',
                                borderColor: 'var(--spectrum-global-color-blue-500)',
                                fontWeight: 600,
                              }
                            : {}
                        }
                      >
                        Group {g.group_number} · {g.eligible_count}
                      </ToggleButton>
                    );
                  })}
                </Flex>
              ) : null}
            </Flex>

            {/* ── Empty / not-enough state ────────────────────────────────── */}
            {!isPending && notEnough && (
              <View
                data-testid="practice-empty"
                backgroundColor="gray-100"
                borderWidth="thin"
                borderColor="red-400"
                borderRadius="regular"
                padding="size-200"
              >
                <Text
                  UNSAFE_style={{ color: 'var(--spectrum-global-color-red-700)' }}
                >
                  {totalEligible === 0
                    ? 'Learn more words first to play.'
                    : `Not enough learned words for this game (need ${minNeeded}, have ${totalEligible}). Learn more words first.`}
                </Text>
              </View>
            )}

            {/* ── Start button ─────────────────────────────────────────────── */}
            <View>
              <Button
                data-testid="start-game"
                variant="accent"
                onPress={handleStart}
                isDisabled={notEnough || isPending}
              >
                Start
              </Button>
              {notEnough && !isPending && (
                <Text
                  UNSAFE_style={{
                    display: 'block',
                    marginTop: '6px',
                    fontSize: '0.8rem',
                    color: 'var(--spectrum-global-color-gray-600)',
                  }}
                >
                  Learn more words to play
                </Text>
              )}
            </View>

          </Flex>
        </SectionCard>
      </Flex>
    </View>
  );
}
