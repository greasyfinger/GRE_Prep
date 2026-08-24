/**
 * Leaderboard section (opt-in). Renders only when VITE_LEADERBOARD_URL is set.
 * Offers a "Sync my score" action (POST /leaderboard/sync) and a link out to
 * the separately deployed leaderboard page. This app never renders the table.
 */
import { useMutation } from '@tanstack/react-query';
import { Button, Content, Flex, Heading, InlineAlert, Text, View } from '@adobe/react-spectrum';
import { leaderboardPageUrl, syncScore, type LeaderboardSyncResult } from '../../api/leaderboard';

export function LeaderboardSection() {
  const pageUrl = leaderboardPageUrl();

  const mutation = useMutation<LeaderboardSyncResult, Error>({
    mutationFn: () => syncScore(),
  });

  // Hidden entirely when the leaderboard is not configured.
  if (!pageUrl) return null;

  const result = mutation.data;

  return (
    <View data-testid="leaderboard-section">
      <Heading level={3}>Leaderboard</Heading>
      <Content>
        <Text>
          Share your progress with friends. Ranking is by words mastered (Done). Your score is a
          snapshot of what you retain right now.
        </Text>
      </Content>
      <Flex gap="size-150" wrap marginTop="size-150" alignItems="center">
        <Button
          variant="primary"
          style="fill"
          onPress={() => mutation.mutate()}
          isDisabled={mutation.isPending}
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

      {mutation.isSuccess && result ? (
        <InlineAlert
          variant={result.ok ? 'positive' : 'notice'}
          marginTop="size-150"
          data-testid="sync-result"
        >
          <Heading>{result.ok ? 'Score synced' : 'Not synced'}</Heading>
          <Content>{result.detail}</Content>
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
