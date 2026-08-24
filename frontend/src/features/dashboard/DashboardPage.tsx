/**
 * Dashboard — the single "where am I / what now" page.
 *
 * Sections (in order):
 *  1. Three pile doorways (To Learn / Learned / Backlog) with counts.
 *  2. Current-group focus: progress bar + stats for the group in progress.
 *  3. Compact plan status + accuracy/retention stat tiles.
 *  4. Group-wise table (Learned / Done / Backlog / Total per group).
 *  5. Collapsed disclosures: weak words, confusion pairs, plan settings.
 */
import { useQuery } from '@tanstack/react-query';
import {
  Divider,
  Flex,
  Heading,
  StatusLight,
  Text,
  View,
} from '@adobe/react-spectrum';
import { Link as RouterLink } from 'react-router-dom';
import { fetchSectionCounts } from '../../api/study';
import {
  fetchMetrics,
  fetchPlanStatus,
  type GroupCompletion,
  type PlanStatus,
} from '../../api/analytics';
import { ApiError, NetworkError } from '../../api/client';
import { BackendUnavailable, ErrorState, LoadingState } from '../../components/states';
import { SectionCard } from '../../components/Card';
import { PlanSettingsForm } from '../progress/PlanSettingsForm';
import { LeaderboardSection } from './LeaderboardSection';

// ─── Helpers ────────────────────────────────────────────────────────────────

function pct(value: number | null | undefined): string {
  return value == null ? '—' : `${Math.round(value * 100)}%`;
}

function pctOf(part: number, total: number): string {
  if (total === 0) return '0%';
  return `${Math.round((part / total) * 100)}%`;
}

const PACE_VARIANT: Record<string, 'positive' | 'notice' | 'negative' | 'neutral'> = {
  ahead: 'positive',
  complete: 'positive',
  on_track: 'positive',
  behind: 'notice',
  not_started: 'neutral',
};

// ─── Pile Doorway Card ────────────────────────────────────────────────────────

interface PileCardProps {
  label: string;
  count: number;
  to: string;
  description: string;
  emphasis?: boolean;
  testId?: string;
}

function PileCard({ label, count, to, description, emphasis, testId }: PileCardProps) {
  return (
    <SectionCard elevated={emphasis} minWidth="size-2400" flex data-testid={testId}>
      <RouterLink to={to} style={{ textDecoration: 'none', color: 'inherit' }}>
        <Flex direction="column" gap="size-100">
          <Text UNSAFE_style={{ fontSize: '2rem', fontWeight: 700 }}>{count}</Text>
          <Heading level={3} margin={0}>
            {label}
          </Heading>
          <Text>{description}</Text>
        </Flex>
      </RouterLink>
    </SectionCard>
  );
}

// ─── Current Group Focus ──────────────────────────────────────────────────────

/**
 * Determine "current group": lowest group where introduced < total.
 * Fallback: lowest group that isn't fully done (done < total).
 * Last fallback: first group.
 */
function findCurrentGroup(groups: GroupCompletion[]): GroupCompletion | null {
  if (!groups || groups.length === 0) return null;
  const sorted = [...groups].sort((a, b) => a.group_number - b.group_number);
  const inProgress = sorted.find((g) => g.introduced < g.total);
  if (inProgress) return inProgress;
  const withBacklog = sorted.find((g) => g.backlog > 0 || g.done < g.total);
  return withBacklog ?? sorted[0] ?? null;
}

function CurrentGroupFocus({ groups }: { groups: GroupCompletion[] }) {
  const group = findCurrentGroup(groups);

  if (!group) {
    return (
      <Text data-testid="current-group-empty">
        No group data yet. Start learning to see your progress.
      </Text>
    );
  }

  const { group_number, total, introduced, done, backlog } = group;
  const learned = introduced - backlog; // introduced AND not backlogged
  const remaining = total - introduced;
  const introPct = total === 0 ? 0 : (introduced / total) * 100;
  const donePct = total === 0 ? 0 : (done / total) * 100;

  return (
    <View data-testid="current-group-section">
      <Heading level={3} marginBottom="size-100">
        Current group: Group {group_number}
      </Heading>
      <View
        backgroundColor="gray-100"
        borderWidth="thin"
        borderColor="gray-300"
        borderRadius="medium"
        padding="size-200"
        data-testid={`current-group-card-${group_number}`}
      >
        <Flex direction="column" gap="size-150">
          {/* Progress bar */}
          <div
            role="img"
            aria-label={`Group ${group_number}: ${introduced} of ${total} introduced, ${done} done`}
            style={{
              position: 'relative',
              height: '12px',
              borderRadius: '6px',
              backgroundColor: 'var(--spectrum-global-color-gray-300, #d3d3d3)',
              overflow: 'hidden',
            }}
          >
            {/* Introduced segment (blue) */}
            <div
              aria-hidden="true"
              style={{
                position: 'absolute',
                left: 0,
                top: 0,
                height: '100%',
                width: `${introPct}%`,
                backgroundColor: 'var(--spectrum-global-color-blue-500, #2680eb)',
                borderRadius: '6px',
                transition: 'width 0.3s ease',
              }}
            />
            {/* Done segment (green) */}
            <div
              aria-hidden="true"
              style={{
                position: 'absolute',
                left: 0,
                top: 0,
                height: '100%',
                width: `${donePct}%`,
                backgroundColor: 'var(--spectrum-global-color-green-500, #2d9d78)',
                borderRadius: '6px',
                transition: 'width 0.3s ease',
              }}
            />
          </div>

          {/* Stats row */}
          <Flex gap="size-300" wrap>
            <View>
              <Text
                UNSAFE_style={{
                  fontSize: '0.8rem',
                  color: 'var(--spectrum-global-color-green-700, #12805c)',
                  fontWeight: 600,
                }}
                data-testid={`current-group-learned`}
              >
                {learned} Learned ({pctOf(learned, total)})
              </Text>
            </View>
            <View>
              <Text
                UNSAFE_style={{
                  fontSize: '0.8rem',
                  color: 'var(--spectrum-global-color-blue-700, #1473e6)',
                  fontWeight: 600,
                }}
                data-testid={`current-group-done`}
              >
                {done} Done
              </Text>
            </View>
            {backlog > 0 && (
              <View>
                <Text
                  UNSAFE_style={{
                    fontSize: '0.8rem',
                    color: 'var(--spectrum-global-color-orange-700, #cb6f10)',
                    fontWeight: 600,
                  }}
                  data-testid={`current-group-backlog`}
                >
                  {backlog} Backlog
                </Text>
              </View>
            )}
            <View>
              <Text
                UNSAFE_style={{
                  fontSize: '0.8rem',
                  color: 'var(--spectrum-global-color-gray-600, #6e6e6e)',
                }}
                data-testid={`current-group-remaining`}
              >
                {remaining} remaining / {total} total
              </Text>
            </View>
          </Flex>
        </Flex>
      </View>
    </View>
  );
}

// ─── Compact Plan + Stat Tiles ────────────────────────────────────────────────

function StatTile({ label, value, testId }: { label: string; value: string; testId?: string }) {
  return (
    <SectionCard minWidth="size-1600" flex data-testid={testId}>
      <Flex direction="column" gap="size-50">
        <Text UNSAFE_style={{ fontSize: '1.4rem', fontWeight: 700 }}>{value}</Text>
        <Text UNSAFE_style={{ fontSize: '0.8rem' }}>{label}</Text>
      </Flex>
    </SectionCard>
  );
}

function PlanSummary({ plan }: { plan: PlanStatus }) {
  const variant = PACE_VARIANT[plan.pace] ?? 'neutral';
  return (
    <View data-testid="dashboard-plan-status">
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
          {plan.projected_completion_date ? (
            <StatTile label="Projected finish" value={plan.projected_completion_date} />
          ) : null}
        </Flex>
        {plan.target_date ? (
          <Text data-testid="target-status">
            Target date <strong>{plan.target_date}</strong>
          </Text>
        ) : null}
      </Flex>
    </View>
  );
}

// ─── Group Table ──────────────────────────────────────────────────────────────

const thStyle: React.CSSProperties = {
  border: '1px solid var(--spectrum-global-color-gray-300, #d3d3d3)',
  padding: '4px 10px',
  textAlign: 'left',
  whiteSpace: 'nowrap',
};

function GroupTable({ groups }: { groups: GroupCompletion[] }) {
  if (!groups || groups.length === 0) {
    return <Text data-testid="group-table-empty">No group data yet.</Text>;
  }

  const sorted = [...groups].sort((a, b) => a.group_number - b.group_number);

  return (
    <div
      style={{ overflowX: 'auto', maxWidth: '100%' }}
      data-testid="group-table-wrapper"
      // Scrollable region must be keyboard-focusable (axe scrollable-region-focusable);
      // the a11y e2e gate requires this even though the element isn't a control.
      // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
      tabIndex={0}
      role="region"
      aria-label="Group-wise progress (scrollable)"
    >
      <table
        data-testid="group-table"
        style={{ borderCollapse: 'collapse', width: '100%', fontSize: '0.9rem' }}
        aria-label="Group-wise progress"
      >
        <thead>
          <tr>
            <th scope="col" style={thStyle}>
              Group
            </th>
            <th scope="col" style={thStyle}>
              Learned
            </th>
            <th scope="col" style={thStyle}>
              Done
            </th>
            <th scope="col" style={thStyle}>
              Backlog
            </th>
            <th scope="col" style={thStyle}>
              Total
            </th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((g) => {
            const learned = g.introduced - g.backlog;
            return (
              <tr key={g.group_number} data-testid={`group-row-${g.group_number}`}>
                <th scope="row" style={thStyle}>
                  Group {g.group_number}
                </th>
                <td style={thStyle}>{learned}</td>
                <td style={thStyle}>{g.done}</td>
                <td style={thStyle}>{g.backlog}</td>
                <td style={thStyle}>{g.total}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

// ─── Disclosure wrapper ────────────────────────────────────────────────────────

function Disclosure({
  summary,
  children,
  testId,
}: {
  summary: string;
  children: React.ReactNode;
  testId?: string;
}) {
  return (
    <View
      borderWidth="thin"
      borderColor="gray-300"
      borderRadius="medium"
      padding="size-150"
      data-testid={testId}
      elementType="details"
    >
      <summary
        style={{
          cursor: 'pointer',
          fontWeight: 600,
          fontSize: '0.95rem',
          listStyle: 'disclosure-closed',
          userSelect: 'none',
        }}
      >
        {summary}
      </summary>
      <div style={{ marginTop: '8px' }}>{children}</div>
    </View>
  );
}

// ─── Weak Words & Confusion helpers (reused from Progress) ───────────────────

function pctFn(value: number | null | undefined): string {
  return value == null ? '—' : `${Math.round(value * 100)}%`;
}

// ─── Main Dashboard Page ──────────────────────────────────────────────────────

export function DashboardPage() {
  const sections = useQuery({
    queryKey: ['sectionCounts'],
    queryFn: ({ signal }) => fetchSectionCounts(signal),
  });

  const metricsQuery = useQuery({
    queryKey: ['analytics', 'metrics'],
    queryFn: ({ signal }) => fetchMetrics(signal),
  });

  const planQuery = useQuery({
    queryKey: ['analytics', 'plan'],
    queryFn: ({ signal }) => fetchPlanStatus(signal),
  });

  // Section counts are required; everything else is supplementary.
  if (sections.isPending) {
    return <LoadingState label="Loading dashboard" />;
  }

  if (sections.isError) {
    if (sections.error instanceof NetworkError) {
      return <BackendUnavailable onRetry={() => void sections.refetch()} />;
    }
    const detail =
      sections.error instanceof ApiError
        ? sections.error.message
        : 'Could not load your dashboard.';
    return <ErrorState description={detail} onRetry={() => void sections.refetch()} />;
  }

  const data = sections.data;
  const metrics = metricsQuery.data;
  const plan = planQuery.data;
  const groups = metrics?.group_completion ?? [];

  return (
    <View data-testid="dashboard-page">
      <Heading level={2}>Dashboard</Heading>

      {/* ── 1. Pile doorways ── */}
      <View marginTop="size-200">
        <Flex direction={{ base: 'column', M: 'row' }} gap="size-300" wrap>
          <PileCard
            label="To Learn"
            count={data.to_learn}
            to="/learn"
            description="Words you haven't started yet."
            testId="pile-to-learn"
          />
          <PileCard
            label="Learned (Review)"
            count={data.learned}
            to="/review"
            description="In the review cycle."
            emphasis={data.learned > 0}
            testId="pile-learned"
          />
          <PileCard
            label="Backlog"
            count={data.backlog}
            to="/backlog"
            description="Parked for later."
            testId="pile-backlog"
          />
        </Flex>
      </View>

      {/* ── 2. Current group focus ── */}
      {metrics && (
        <>
          <Divider size="S" marginY="size-300" />
          <CurrentGroupFocus groups={groups} />
        </>
      )}

      {/* ── 3. Plan status + accuracy tiles ── */}
      {plan && (
        <>
          <Divider size="S" marginY="size-300" />
          <Heading level={3}>Study plan</Heading>
          <PlanSummary plan={plan} />
        </>
      )}
      {metrics && (
        <View marginTop="size-200">
          <Flex gap="size-200" wrap>
            <StatTile
              label={`Recent accuracy (last ${metrics.recent_window})`}
              value={pct(metrics.recent_accuracy?.accuracy)}
              testId="stat-recent-accuracy"
            />
            <StatTile
              label="Overall accuracy"
              value={pct(metrics.overall_accuracy?.accuracy)}
              testId="stat-overall-accuracy"
            />
            <StatTile
              label="Retention estimate"
              value={pct(metrics.retention_estimate)}
              testId="stat-retention"
            />
            <StatTile label="Total reviews" value={String(metrics.total_reviews)} />
          </Flex>
        </View>
      )}

      {/* ── 4. Group-wise table ── */}
      {metrics && (
        <>
          <Divider size="S" marginY="size-300" />
          <Heading level={3}>All groups</Heading>
          <GroupTable groups={groups} />
        </>
      )}

      {/* ── Overdue banner ── */}
      {/* Note: section counts don't include overdue; suppress this or compute from pile */}

      {/* ── 5. Collapsed: weak words, confusion pairs, plan settings ── */}
      <View marginTop="size-300">
        <Flex direction={{ base: 'column', M: 'row' }} gap="size-300" wrap>
          {metrics && (metrics.weak_words ?? []).length > 0 && (
            <View flex minWidth="size-3000">
              <Disclosure summary="Weak words" testId="weak-words-disclosure">
                <div
                  style={{ overflowX: 'auto', maxWidth: '100%' }}
                  // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
                  tabIndex={0}
                  role="region"
                  aria-label="Weak words (scrollable)"
                >
                  <table
                    data-testid="weak-words-table"
                    style={{ borderCollapse: 'collapse', width: '100%' }}
                  >
                    <caption style={{ textAlign: 'left', fontWeight: 600 }}>Weak words</caption>
                    <thead>
                      <tr>
                        <th scope="col" style={thStyle}>Word</th>
                        <th scope="col" style={thStyle}>Attempts</th>
                        <th scope="col" style={thStyle}>Incorrect</th>
                        <th scope="col" style={thStyle}>Error rate</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(metrics.weak_words ?? []).map((w) => (
                        <tr key={w.word_id}>
                          <th scope="row" style={thStyle}>
                            <RouterLink to={`/words/${w.slug}`}>{w.word}</RouterLink>
                          </th>
                          <td style={thStyle}>{w.attempts}</td>
                          <td style={thStyle}>{w.incorrect}</td>
                          <td style={thStyle}>{pctFn(w.error_rate)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Disclosure>
            </View>
          )}
          {metrics && (metrics.confusion_pairs ?? []).length > 0 && (
            <View flex minWidth="size-3000">
              <Disclosure summary="Confusion pairs" testId="confusion-pairs-disclosure">
                <ul data-testid="confusion-pairs" style={{ paddingLeft: '1.2rem', margin: 0 }}>
                  {(metrics.confusion_pairs ?? []).map((p) => (
                    <li key={`${p.word_id}-${p.other_word_id}`}>
                      <RouterLink to={`/words/${p.slug}`}>{p.slug}</RouterLink> ↔{' '}
                      <RouterLink to={`/words/${p.other_slug}`}>{p.other_slug}</RouterLink> ({p.count})
                    </li>
                  ))}
                </ul>
              </Disclosure>
            </View>
          )}
        </Flex>
      </View>

      <View marginTop="size-300">
        <Disclosure summary="Plan settings" testId="plan-settings-disclosure">
          <PlanSettingsForm />
        </Disclosure>
      </View>

      <View marginTop="size-300">
        <LeaderboardSection />
      </View>
    </View>
  );
}
