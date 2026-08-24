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
  Checkbox,
  CheckboxGroup,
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

type GameKind = 'quiz' | 'matching';

interface GameState {
  kind: GameKind;
  type: GameType;
  groups: number[];
}

// Minimum eligible words required to start each game type.
const MIN_ELIGIBLE: Record<GameKind, number> = { quiz: 4, matching: 2 };

export function PracticePage() {
  const [gameKind, setGameKind] = useState<GameKind>('quiz');
  const [gameType, setGameType] = useState<GameType>('definition');
  const [selectedGroups, setSelectedGroups] = useState<number[]>([]);
  const [activeGame, setActiveGame] = useState<GameState | null>(null);

  const { data: options, isFetching } = useQuery({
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
    <View data-testid="practice-page" paddingTop="size-300">
      <Heading level={2}>Practice</Heading>

      {/* ── Game selector ───────────────────────────────────────────── */}
      <Flex direction="column" gap="size-200" marginTop="size-300">
        <Heading level={3} UNSAFE_style={{ fontSize: '1rem', margin: 0 }}>
          Game
        </Heading>
        <Flex gap="size-150" wrap>
          <ToggleButton
            data-testid="game-quiz"
            isSelected={gameKind === 'quiz'}
            onPress={() => setGameKind('quiz')}
          >
            Quiz
          </ToggleButton>
          <ToggleButton
            data-testid="game-matching"
            isSelected={gameKind === 'matching'}
            onPress={() => setGameKind('matching')}
          >
            Matching
          </ToggleButton>
        </Flex>

        {/* ── Type selector ─────────────────────────────────────────── */}
        <Heading level={3} UNSAFE_style={{ fontSize: '1rem', margin: 0 }}>
          Type
        </Heading>
        <Flex gap="size-150" wrap>
          <ToggleButton
            data-testid="type-definition"
            isSelected={gameType === 'definition'}
            onPress={() => handleTypeChange('definition')}
          >
            Definition
          </ToggleButton>
          <ToggleButton
            data-testid="type-synonym"
            isSelected={gameType === 'synonym'}
            onPress={() => handleTypeChange('synonym')}
          >
            Synonym
          </ToggleButton>
          <ToggleButton
            data-testid="type-both"
            isSelected={gameType === 'both'}
            onPress={() => handleTypeChange('both')}
          >
            Both
          </ToggleButton>
        </Flex>

        {/* ── Group selector ────────────────────────────────────────── */}
        <Heading level={3} UNSAFE_style={{ fontSize: '1rem', margin: 0 }}>
          Groups{' '}
          <Text UNSAFE_style={{ fontWeight: 400, fontSize: '0.875rem', color: 'inherit' }}>
            (empty = all)
          </Text>
        </Heading>

        {isFetching ? (
          <ProgressCircle aria-label="Loading groups…" isIndeterminate size="S" />
        ) : options && options.groups.length > 0 ? (
          <CheckboxGroup
            aria-label="Select groups"
            value={selectedGroups.map(String)}
            onChange={(vals) => setSelectedGroups(vals.map(Number))}
          >
            <Flex gap="size-100" wrap>
              {options.groups.map((g) => (
                <Checkbox
                  key={g.group_number}
                  data-testid={`group-option-${g.group_number}`}
                  value={String(g.group_number)}
                >
                  Group {g.group_number} ({g.eligible_count})
                </Checkbox>
              ))}
            </Flex>
          </CheckboxGroup>
        ) : null}

        {/* ── Empty / not-enough state ──────────────────────────────── */}
        {!isFetching && notEnough && (
          <View
            data-testid="practice-empty"
            backgroundColor="gray-100"
            borderRadius="regular"
            padding="size-200"
          >
            <Text>
              {totalEligible === 0
                ? 'Learn more words first to play.'
                : `Not enough learned words for this game (need ${minNeeded}, have ${totalEligible}). Learn more words first to play.`}
            </Text>
          </View>
        )}

        {/* ── Start button ──────────────────────────────────────────── */}
        <Button
          data-testid="start-game"
          variant="cta"
          onPress={handleStart}
          isDisabled={notEnough || isFetching}
          UNSAFE_style={{ alignSelf: 'flex-start' }}
        >
          Start
        </Button>
      </Flex>
    </View>
  );
}
