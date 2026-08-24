/**
 * Tests formerly covering ProgressPage — now repointed to DashboardPage.
 * The /progress route was removed; Dashboard is the unified page.
 * Tests for features dropped from Dashboard (charts, motivation cards) are removed.
 * Tests for features carried into Dashboard are retained under the new testids.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import { renderWithProviders } from '../../test/renderWithProviders';
import { DashboardPage } from '../dashboard/DashboardPage';

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

const PLAN = {
  today: '2026-01-10',
  start_date: '2026-01-01',
  target_date: '2026-03-01',
  total_words: 100,
  daily_target: 10,
  introduced_words: 40,
  elapsed_study_days: 10,
  expected_words: 100,
  remaining_words: 60,
  ahead_by_words: -60,
  drift_study_days: -6,
  days_since_activity: 1,
  inactive: false,
  projected_completion_date: '2026-01-16',
  required_daily_pace: 1.2,
  meets_target: true,
  pace: 'behind',
  status_label: 'Behind plan',
  status_detail: 'Behind by 60 words. A focused session brings you back to pace.',
};

const METRICS = {
  generated_at: '2026-01-10T12:00:00Z',
  active_words: 100,
  introduced_words: 40,
  total_reviews: 55,
  overall_accuracy: { total: 55, correct: 44, accuracy: 0.8 },
  recent_accuracy: { total: 50, correct: 45, accuracy: 0.9 },
  recent_window: 50,
  retention_estimate: 0.87,
  confidence_distribution: { high: 20, medium: 15, low: 5, unknown: 0 },
  weak_words: [
    {
      word_id: 1,
      slug: 'abate',
      word: 'abate',
      attempts: 4,
      incorrect: 3,
      lapses: 2,
      error_rate: 0.75,
      retrievability: 0.4,
    },
  ],
  confusion_pairs: [
    { word_id: 1, slug: 'abate', other_word_id: 2, other_slug: 'cogent', count: 2 },
  ],
  daily_activity: [
    { day: '2026-01-09', reviews: 5, correct: 4, introduced: 2 },
    { day: '2026-01-10', reviews: 3, correct: 3, introduced: 1 },
  ],
  group_completion: [
    { group_number: 1, total: 50, introduced: 30, done: 10, backlog: 0, introduced_fraction: 0.6 },
    { group_number: 2, total: 50, introduced: 10, done: 2, backlog: 1, introduced_fraction: 0.2 },
  ],
};

function routedFetch(overrides: Record<string, unknown> = {}) {
  return vi.fn((input: RequestInfo | URL) => {
    const url = typeof input === 'string' ? input : input.toString();
    if (url.includes('/analytics/plan/settings')) {
      return Promise.resolve(
        jsonResponse(
          overrides.settings ?? {
            timezone: 'America/New_York',
            study_days: [1, 2, 3, 4, 5],
            daily_target: 10,
            daily_new_limit: 10,
            total_words: 100,
            start_date: '2026-01-01',
            target_date: '2026-03-01',
          },
        ),
      );
    }
    if (url.includes('/analytics/plan')) {
      return Promise.resolve(jsonResponse(overrides.plan ?? PLAN));
    }
    if (url.includes('/analytics/metrics')) {
      return Promise.resolve(jsonResponse(overrides.metrics ?? METRICS));
    }
    if (url.includes('/analytics/motivation')) {
      return Promise.resolve(jsonResponse([]));
    }
    if (url.includes('/study/sections')) {
      return Promise.resolve(
        jsonResponse(overrides.sections ?? { to_learn: 60, learned: 30, backlog: 10, total: 100 }),
      );
    }
    return Promise.resolve(jsonResponse({}, 404));
  });
}

describe('Dashboard (formerly Progress) — carried-over tests', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', routedFetch());
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('shows a loading state first', () => {
    vi.stubGlobal('fetch', vi.fn().mockReturnValue(new Promise(() => {})));
    renderWithProviders(<DashboardPage />);
    expect(screen.getByTestId('loading-state')).toBeInTheDocument();
  });

  it('renders the group-wise table with data', async () => {
    renderWithProviders(<DashboardPage />);
    await waitFor(() => expect(screen.getByTestId('dashboard-page')).toBeInTheDocument());

    await waitFor(() => expect(screen.getByTestId('group-table')).toBeInTheDocument());
    const table = screen.getByTestId('group-table');
    expect(table).toHaveTextContent('Group 1');
    expect(table).toHaveTextContent('Group 2');
  });

  it('renders plan status reconciling with the API', async () => {
    renderWithProviders(<DashboardPage />);
    await waitFor(() => expect(screen.getByTestId('dashboard-page')).toBeInTheDocument());
    await waitFor(() =>
      expect(screen.getByTestId('dashboard-plan-status')).toBeInTheDocument(),
    );
    expect(screen.getByTestId('dashboard-plan-status')).toHaveTextContent('Behind plan');
    expect(screen.getByTestId('stat-introduced')).toHaveTextContent('40 / 100');
    // Pacing-pressure tiles/text removed by design; target date still shown factually.
    expect(screen.queryByTestId('stat-drift')).not.toBeInTheDocument();
    expect(screen.getByTestId('target-status')).toHaveTextContent(/Target date/i);
  });

  it('renders accuracy and retention metrics', async () => {
    renderWithProviders(<DashboardPage />);
    await waitFor(() => expect(screen.getByTestId('dashboard-page')).toBeInTheDocument());
    await waitFor(() =>
      expect(screen.getByTestId('stat-recent-accuracy')).toBeInTheDocument(),
    );
    expect(screen.getByTestId('stat-recent-accuracy')).toHaveTextContent('90%');
    expect(screen.getByTestId('stat-overall-accuracy')).toHaveTextContent('80%');
    expect(screen.getByTestId('stat-retention')).toHaveTextContent('87%');
  });

  it('weak words and confusion pairs are inside disclosures (reachable but de-emphasized)', async () => {
    renderWithProviders(<DashboardPage />);
    await waitFor(() => expect(screen.getByTestId('dashboard-page')).toBeInTheDocument());

    await waitFor(() =>
      expect(screen.getByTestId('weak-words-disclosure')).toBeInTheDocument(),
    );
    expect(screen.getByTestId('confusion-pairs-disclosure')).toBeInTheDocument();

    expect(screen.getByTestId('weak-words-table')).toHaveTextContent('abate');
    expect(screen.getByTestId('confusion-pairs')).toHaveTextContent('cogent');
  });

  it('shows a backend-unavailable state on network error', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('down')));
    renderWithProviders(<DashboardPage />);
    await waitFor(() => expect(screen.getByTestId('backend-unavailable')).toBeInTheDocument());
  });

  it('shows empty group table state when group_completion is empty', async () => {
    vi.stubGlobal(
      'fetch',
      routedFetch({ metrics: { ...METRICS, group_completion: [] } }),
    );
    renderWithProviders(<DashboardPage />);
    await waitFor(() => expect(screen.getByTestId('dashboard-page')).toBeInTheDocument());
    await waitFor(() =>
      expect(screen.getByTestId('current-group-empty')).toBeInTheDocument(),
    );
  });

  it('does NOT render motivation cards on the dashboard', async () => {
    renderWithProviders(<DashboardPage />);
    await waitFor(() => expect(screen.getByTestId('dashboard-page')).toBeInTheDocument());
    await waitFor(() => expect(screen.getByTestId('group-table')).toBeInTheDocument());
    expect(screen.queryByTestId('motivation-cards')).not.toBeInTheDocument();
    expect(screen.queryByTestId('motivation-card-sourced')).not.toBeInTheDocument();
  });
});
