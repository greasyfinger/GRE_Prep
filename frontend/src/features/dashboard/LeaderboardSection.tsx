/**
 * Leaderboard section (opt-in). Renders only when VITE_LEADERBOARD_URL is set.
 *
 * Lets the learner set/edit their display name (persisted via plan settings),
 * push their score (POST /leaderboard/sync), and open the deployed leaderboard
 * page. On a name collision (name_taken) it asks them to pick another name.
 * This app never renders the ranked table — the deployed app owns that. The
 * owner token is backend-only and never touched here.
 */
import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Button,
  Content,
  Flex,
  Heading,
  InlineAlert,
  TextField,
  View,
} from '@adobe/react-spectrum';
import { fetchPlanSettings, updatePlanSettings } from '../../api/analytics';
import { leaderboardPageUrl, syncScore, type LeaderboardSyncResult } from '../../api/leaderboard';

export function LeaderboardSection() {
  const pageUrl = leaderboardPageUrl();
  const queryClient = useQueryClient();
  const [name, setName] = useState('');
  const [nameLoaded, setNameLoaded] = useState(false);

  // Load the saved display name once so the field is prefilled.
  useQuery({
    queryKey: ['planSettings'],
    queryFn: async ({ signal }) => {
      const plan = await fetchPlanSettings(signal);
      if (!nameLoaded) {
        setName(plan.leaderboard_username ?? '');
        setNameLoaded(true);
      }
      return plan;
    },
    enabled: pageUrl != null,
  });

  const mutation = useMutation<LeaderboardSyncResult, Error>({
    mutationFn: async () => {
      // Persist the name first (so the backend syncs under the current name),
      // then push the score.
      await updatePlanSettings({ leaderboard_username: name.trim(), clear_target_date: false });
      queryClient.invalidateQueries({ queryKey: ['planSettings'] });
      return syncScore();
    },
  });

  // Hidden entirely when the leaderboard is not configured.
  if (!pageUrl) return null;

  const result = mutation.data;

  return (
    <View data-testid="leaderboard-section">
      <Heading level={3}>Leaderboard</Heading>
      <Content>
        Share your progress with friends. Ranking is by words mastered (Done); your score is a
        snapshot of what you retain right now.
      </Content>

      <Flex direction="column" gap="size-150" marginTop="size-150" maxWidth="size-4600">
        <TextField
          label="Display name"
          value={name}
          onChange={setName}
          data-testid="leaderboard-username"
          description="Your name on the shared leaderboard."
        />
        <Flex gap="size-150" wrap alignItems="center">
          <Button
            variant="primary"
            style="fill"
            onPress={() => mutation.mutate()}
            isDisabled={mutation.isPending || name.trim().length === 0}
            data-testid="sync-score"
          >
            {mutation.isPending ? 'Syncing…' : 'Sync my score'}
          </Button>
          <a
            href={pageUrl}
            target="_blank"
            rel="noopener noreferrer"
            data-testid="leaderboard-link"
            style={{ color: 'var(--spectrum-global-color-blue-600)' }}
          >
            View leaderboard →
          </a>
        </Flex>
      </Flex>

      {mutation.isSuccess && result ? (
        <InlineAlert
          variant={result.ok ? 'positive' : 'notice'}
          marginTop="size-150"
          data-testid={result.name_taken ? 'sync-name-taken' : 'sync-result'}
        >
          <Heading>{result.ok ? 'Score synced' : result.name_taken ? 'Name taken' : 'Not synced'}</Heading>
          <Content>
            {result.name_taken
              ? 'That name is already taken. Pick a different display name and sync again.'
              : result.detail}
          </Content>
        </InlineAlert>
      ) : null}
      {mutation.isError ? (
        <InlineAlert variant="negative" marginTop="size-150" data-testid="sync-error">
          <Heading>Could not sync</Heading>
          <Content>The leaderboard could not be reached. Your progress is unaffected.</Content>
        </InlineAlert>
      ) : null}
    </View>
  );
}
