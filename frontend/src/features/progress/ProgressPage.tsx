/**
 * Progress & plan page: schedule-drift status, accuracy/retention, confidence
 * distribution, weak words, confusion pairs, group completion, daily activity,
 * and motivation cards. All values come from the analytics API and reconcile
 * with it; charts carry text alternatives; layout is responsive.
 */
import { useQuery } from '@tanstack/react-query';
import { Divider, Flex, Heading, StatusLight, Text, View } from '@adobe/react-spectrum';
import { Link as RouterLink } from 'react-router-dom';
import {
  fetchMetrics,
  fetchMotivation,
  fetchPlanStatus,
  type Metrics,
  type PlanStatus,
} from '../../api/analytics';
import { ApiError, NetworkError } from '../../api/client';
import { BackendUnavailable, ErrorState, LoadingState } from '../../components/states';
import { AccessibleBarChart, type BarDatum } from './AccessibleBarChart';
import { MotivationCards } from './MotivationCards';
import { PlanSettingsForm } from './PlanSettingsForm';

const PACE_VARIANT: Record<string, 'positive' | 'notice' | 'negative' | 'neutral'> = {
  ahead: 'positive',
  complete: 'positive',
  on_track: 'positive',
  behind: 'notice',
  not_started: 'neutral',
};

function pct(value: number | null | undefined): string {
  return value == null ? '—' : `${Math.round(value * 100)}%`;
}

function StatTile({ label, value, testId }: { label: string; value: string; testId?: string }) {
  return (
    <View
      backgroundColor="gray-100"
      borderWidth="thin"
      borderColor="gray-300"
      borderRadius="medium"
      padding="size-200"
      minWidth="size-1600"
      flex
      data-testid={testId}
    >
      <Flex direction="column" gap="size-50">
        <Text UNSAFE_style={{ fontSize: '1.6rem', fontWeight: 700 }}>{value}</Text>
        <Text UNSAFE_style={{ fontSize: '0.85rem' }}>{label}</Text>
      </Flex>
    </View>
  );
}

function PlanStatusSection({ plan }: { plan: PlanStatus }) {
  const variant = PACE_VARIANT[plan.pace] ?? 'neutral';
  return (
    <View data-testid="plan-status">
      <Flex direction="column" gap="size-100">
        <StatusLight variant={variant} role="status" aria-label={plan.status_label}>
          {plan.status_label}
        </StatusLight>
        <Text>{plan.status_detail}</Text>
        <Flex gap="size-200" wrap marginTop="size-100">
          <StatTile
            label="Introduced"
            value={`${plan.introduced_words} / ${plan.total_words}`}
            testId="stat-introduced"
          />
          <StatTile label="Expected today" value={String(plan.expected_words)} />
          <StatTile
            label={plan.ahead_by_words >= 0 ? 'Ahead by' : 'Behind by'}
            value={`${Math.abs(plan.ahead_by_words)} words`}
            testId="stat-drift"
          />
          {plan.projected_completion_date ? (
            <StatTile label="Projected finish" value={plan.projected_completion_date} />
          ) : null}
        </Flex>
        {plan.target_date ? (
          <Text data-testid="target-status">
            Target date <strong>{plan.target_date}</strong>:{' '}
            {plan.meets_target ? 'on track to meet it.' : 'current pace misses it.'}
          </Text>
        ) : null}
      </Flex>
    </View>
  );
}

function ConfidenceSection({ metrics }: { metrics: Metrics }) {
  const order = ['high', 'medium', 'low', 'unknown'];
  const dist = metrics.confidence_distribution;
  const data: BarDatum[] = order
    .filter((k) => k in dist)
    .map((k) => ({ label: k, value: dist[k] ?? 0 }));
  return (
    <AccessibleBarChart
      title="Confidence distribution (derived from retrievability)"
      data={data}
      valueLabel="Words"
      testId="confidence-chart"
    />
  );
}

function ActivitySection({ metrics }: { metrics: Metrics }) {
  // Show the last 14 days for a compact, readable chart.
  const recent = (metrics.daily_activity ?? []).slice(-14);
  const data: BarDatum[] = recent.map((d) => ({
    label: d.day.slice(5), // MM-DD
    value: d.reviews,
    secondary: d.correct,
    secondaryLabel: 'Correct',
  }));
  return (
    <AccessibleBarChart
      title="Daily reviews (last 14 days)"
      data={data}
      valueLabel="Reviews"
      testId="activity-chart"
    />
  );
}

function WeakWordsSection({ metrics }: { metrics: Metrics }) {
  const weakWords = metrics.weak_words ?? [];
  if (weakWords.length === 0) {
    return <Text data-testid="weak-words-empty">No trouble words yet — nice work.</Text>;
  }
  return (
    <table data-testid="weak-words-table" style={{ borderCollapse: 'collapse', width: '100%' }}>
      <caption style={{ textAlign: 'left', fontWeight: 600 }}>Weak words</caption>
      <thead>
        <tr>
          <th scope="col" style={thStyle}>
            Word
          </th>
          <th scope="col" style={thStyle}>
            Attempts
          </th>
          <th scope="col" style={thStyle}>
            Incorrect
          </th>
          <th scope="col" style={thStyle}>
            Error rate
          </th>
        </tr>
      </thead>
      <tbody>
        {weakWords.map((w) => (
          <tr key={w.word_id}>
            <th scope="row" style={thStyle}>
              <RouterLink to={`/words/${w.slug}`}>{w.word}</RouterLink>
            </th>
            <td style={thStyle}>{w.attempts}</td>
            <td style={thStyle}>{w.incorrect}</td>
            <td style={thStyle}>{pct(w.error_rate)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ConfusionSection({ metrics }: { metrics: Metrics }) {
  const pairs = metrics.confusion_pairs ?? [];
  if (pairs.length === 0) {
    return <Text data-testid="confusion-empty">No confusion pairs detected yet.</Text>;
  }
  return (
    <ul data-testid="confusion-pairs" style={{ paddingLeft: '1.2rem', margin: 0 }}>
      {pairs.map((p) => (
        <li key={`${p.word_id}-${p.other_word_id}`}>
          <RouterLink to={`/words/${p.slug}`}>{p.slug}</RouterLink> ↔{' '}
          <RouterLink to={`/words/${p.other_slug}`}>{p.other_slug}</RouterLink> ({p.count})
        </li>
      ))}
    </ul>
  );
}

function GroupCompletionSection({ metrics }: { metrics: Metrics }) {
  const data: BarDatum[] = (metrics.group_completion ?? []).map((g) => ({
    label: `G${g.group_number}`,
    value: g.introduced,
    secondary: g.total,
    secondaryLabel: 'Total',
  }));
  return (
    <AccessibleBarChart
      title="Group completion (introduced of total)"
      data={data}
      valueLabel="Introduced"
      testId="group-chart"
    />
  );
}

export function ProgressPage() {
  const planQuery = useQuery({
    queryKey: ['analytics', 'plan'],
    queryFn: ({ signal }) => fetchPlanStatus(signal),
  });
  const metricsQuery = useQuery({
    queryKey: ['analytics', 'metrics'],
    queryFn: ({ signal }) => fetchMetrics(signal),
  });
  const motivationQuery = useQuery({
    queryKey: ['analytics', 'motivation'],
    queryFn: ({ signal }) => fetchMotivation(signal),
  });

  if (planQuery.isPending || metricsQuery.isPending) {
    return <LoadingState label="Loading progress" />;
  }

  const error = planQuery.error ?? metricsQuery.error;
  if (planQuery.isError || metricsQuery.isError) {
    if (error instanceof NetworkError) {
      return (
        <BackendUnavailable
          onRetry={() => {
            void planQuery.refetch();
            void metricsQuery.refetch();
          }}
        />
      );
    }
    const detail = error instanceof ApiError ? error.message : 'Could not load your progress.';
    return (
      <ErrorState
        description={detail}
        onRetry={() => {
          void planQuery.refetch();
          void metricsQuery.refetch();
        }}
      />
    );
  }

  const plan = planQuery.data;
  const metrics = metricsQuery.data;

  return (
    <View data-testid="progress-page">
      <Heading level={2}>Progress &amp; plan</Heading>

      {motivationQuery.data ? <MotivationCards cards={motivationQuery.data} /> : null}

      <View marginTop="size-300">
        <Heading level={3}>Study plan</Heading>
        <PlanStatusSection plan={plan} />
      </View>

      <Divider size="S" marginY="size-300" />

      <Heading level={3}>Accuracy &amp; retention</Heading>
      <Flex gap="size-200" wrap>
        <StatTile
          label={`Recent accuracy (last ${metrics.recent_window})`}
          value={pct(metrics.recent_accuracy.accuracy)}
          testId="stat-recent-accuracy"
        />
        <StatTile
          label="Overall accuracy"
          value={pct(metrics.overall_accuracy.accuracy)}
          testId="stat-overall-accuracy"
        />
        <StatTile
          label="Retention estimate"
          value={pct(metrics.retention_estimate)}
          testId="stat-retention"
        />
        <StatTile label="Total reviews" value={String(metrics.total_reviews)} />
      </Flex>

      <Divider size="S" marginY="size-300" />

      <Flex direction={{ base: 'column', M: 'row' }} gap="size-400" wrap>
        <View flex minWidth="size-3000">
          <Heading level={3}>Confidence</Heading>
          <ConfidenceSection metrics={metrics} />
        </View>
        <View flex minWidth="size-3000">
          <Heading level={3}>Group completion</Heading>
          <GroupCompletionSection metrics={metrics} />
        </View>
      </Flex>

      <Divider size="S" marginY="size-300" />

      <Heading level={3}>Daily activity</Heading>
      <ActivitySection metrics={metrics} />

      <Divider size="S" marginY="size-300" />

      <Flex direction={{ base: 'column', M: 'row' }} gap="size-400" wrap>
        <View flex minWidth="size-3000">
          <Heading level={3}>Weak words</Heading>
          <WeakWordsSection metrics={metrics} />
        </View>
        <View flex minWidth="size-3000">
          <Heading level={3}>Confusion pairs</Heading>
          <ConfusionSection metrics={metrics} />
        </View>
      </Flex>

      <Divider size="S" marginY="size-300" />

      <Heading level={3}>Plan settings</Heading>
      <PlanSettingsForm />
    </View>
  );
}

const thStyle: React.CSSProperties = {
  border: '1px solid var(--spectrum-global-color-gray-300, #d3d3d3)',
  padding: '4px 8px',
  textAlign: 'left',
};
