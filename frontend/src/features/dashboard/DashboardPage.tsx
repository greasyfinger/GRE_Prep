import { useQuery } from '@tanstack/react-query';
import { Flex, Heading, StatusLight, Text, View } from '@adobe/react-spectrum';
import { Link as RouterLink } from 'react-router-dom';
import { fetchPileCounts } from '../../api/catalog';
import { fetchMotivation, fetchPlanStatus } from '../../api/analytics';
import { ApiError, NetworkError } from '../../api/client';
import { BackendUnavailable, ErrorState, LoadingState } from '../../components/states';
import { MotivationCards } from '../progress/MotivationCards';

interface PileCardProps {
  label: string;
  count: number;
  to: string;
  description: string;
  emphasis?: boolean;
}

function PileCard({ label, count, to, description, emphasis }: PileCardProps) {
  return (
    <View
      backgroundColor={emphasis ? 'gray-200' : 'gray-100'}
      borderWidth="thin"
      borderColor={emphasis ? 'blue-400' : 'gray-300'}
      borderRadius="medium"
      padding="size-300"
      minWidth="size-2400"
      flex
    >
      <RouterLink to={to} style={{ textDecoration: 'none', color: 'inherit' }}>
        <Flex direction="column" gap="size-100">
          <Text UNSAFE_style={{ fontSize: '2rem', fontWeight: 700 }}>{count}</Text>
          <Heading level={3} margin={0}>
            {label}
          </Heading>
          <Text>{description}</Text>
        </Flex>
      </RouterLink>
    </View>
  );
}

const PACE_VARIANT: Record<string, 'positive' | 'notice' | 'negative' | 'neutral'> = {
  ahead: 'positive',
  complete: 'positive',
  on_track: 'positive',
  behind: 'notice',
  not_started: 'neutral',
};

export function DashboardPage() {
  const {
    data,
    isPending,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ['pileCounts'],
    queryFn: ({ signal }) => fetchPileCounts(signal),
  });

  // Motivation + plan status are supplementary: the dashboard renders even if
  // these fail (the core pile view is the primary, required content).
  const motivation = useQuery({
    queryKey: ['analytics', 'motivation'],
    queryFn: ({ signal }) => fetchMotivation(signal),
  });
  const plan = useQuery({
    queryKey: ['analytics', 'plan'],
    queryFn: ({ signal }) => fetchPlanStatus(signal),
  });

  if (isPending) {
    return <LoadingState label="Loading dashboard" />;
  }

  if (isError) {
    if (error instanceof NetworkError) {
      return <BackendUnavailable onRetry={() => void refetch()} />;
    }
    const detail = error instanceof ApiError ? error.message : 'Could not load your dashboard.';
    return <ErrorState description={detail} onRetry={() => void refetch()} />;
  }

  return (
    <View data-testid="dashboard-page">
      <Heading level={2}>Dashboard</Heading>
      <Text>
        You have <strong>{data.total}</strong> words in your catalog.
        {data.overdue > 0 ? ` ${data.overdue} are overdue.` : ''}
      </Text>
      {plan.data ? (
        <View marginTop="size-200" data-testid="dashboard-plan-status">
          <StatusLight
            variant={PACE_VARIANT[plan.data.pace] ?? 'neutral'}
            role="status"
            aria-label={plan.data.status_label}
          >
            {plan.data.status_label}
          </StatusLight>
          <Text>{plan.data.status_detail}</Text>
        </View>
      ) : null}
      {motivation.data && motivation.data.length > 0 ? (
        <View marginTop="size-300">
          <MotivationCards cards={motivation.data} />
        </View>
      ) : null}
      <View marginTop="size-300">
        <Flex direction={{ base: 'column', M: 'row' }} gap="size-300" wrap>
          <PileCard
            label="Not Done"
            count={data.not_done}
            to="/piles/not_done"
            description="Words you haven't started yet."
          />
          <PileCard
            label="Revision"
            count={data.revision}
            to="/piles/revision"
            description="Learning or due for review."
            emphasis={data.revision > 0}
          />
          <PileCard
            label="Done"
            count={data.done}
            to="/piles/done"
            description="Introduced and not currently due."
          />
        </Flex>
      </View>
      {data.overdue > 0 ? (
        <View marginTop="size-300" data-testid="overdue-banner">
          <Text>
            <strong>{data.overdue}</strong> overdue{' '}
            {data.overdue === 1 ? 'word needs' : 'words need'} review.
          </Text>
        </View>
      ) : null}
    </View>
  );
}
