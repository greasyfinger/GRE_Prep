import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import { renderWithProviders } from '../../test/renderWithProviders';
import { DashboardPage } from './DashboardPage';

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

const SECTION_COUNTS = { to_learn: 5, learned: 3, backlog: 1, total: 9 };

const PLAN = {
  today: '2026-01-10',
  start_date: '2026-01-01',
  target_date: '2026-03-01',
  total_words: 9,
  daily_target: 5,
  introduced_words: 4,
  elapsed_study_days: 5,
  expected_words: 25,
  remaining_words: 5,
  ahead_by_words: -21,
  drift_study_days: -4,
  days_since_activity: 0,
  inactive: false,
  projected_completion_date: '2026-04-01',
  required_daily_pace: 1.0,
  meets_target: false,
  pace: 'behind',
  status_label: 'Behind plan',
  status_detail: 'Behind by 21 words.',
};

const METRICS = {
  generated_at: '2026-01-10T12:00:00Z',
  active_words: 9,
  introduced_words: 4,
  total_reviews: 10,
  overall_accuracy: { total: 10, correct: 8, accuracy: 0.8 },
  recent_accuracy: { total: 10, correct: 9, accuracy: 0.9 },
  recent_window: 50,
  retention_estimate: 0.87,
  confidence_distribution: { high: 3, medium: 1, low: 0, unknown: 0 },
  weak_words: [],
  confusion_pairs: [],
  daily_activity: [],
  group_completion: [
    { group_number: 1, total: 5, introduced: 3, done: 1, backlog: 0, introduced_fraction: 0.6 },
    { group_number: 2, total: 4, introduced: 1, done: 0, backlog: 1, introduced_fraction: 0.25 },
  ],
};

function routedFetch(overrides: Record<string, unknown> = {}) {
  return vi.fn((input: RequestInfo | URL) => {
    const url = typeof input === 'string' ? input : input.toString();
    if (url.includes('/analytics/plan/settings')) {
      return Promise.resolve(
        jsonResponse(
          overrides.settings ?? {
            timezone: 'UTC',
            study_days: [],
            daily_target: 5,
            daily_new_limit: 5,
            total_words: 9,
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
      return Promise.resolve(jsonResponse(overrides.motivation ?? []));
    }
    if (url.includes('/study/sections')) {
      return Promise.resolve(jsonResponse(overrides.sections ?? SECTION_COUNTS));
    }
    return Promise.resolve(jsonResponse({}, 404));
  });
}

describe('DashboardPage', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', routedFetch());
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('shows a loading state first', () => {
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockReturnValue(new Promise(() => {}));
    renderWithProviders(<DashboardPage />);
    expect(screen.getByTestId('loading-state')).toBeInTheDocument();
  });

  it('renders the three pile doorways with correct counts', async () => {
    renderWithProviders(<DashboardPage />);
    await waitFor(() => expect(screen.getByTestId('dashboard-page')).toBeInTheDocument());

    const toLearn = screen.getByTestId('pile-to-learn');
    expect(toLearn).toHaveTextContent('5');
    expect(toLearn).toHaveTextContent('To Learn');

    const learned = screen.getByTestId('pile-learned');
    expect(learned).toHaveTextContent('3');
    expect(learned).toHaveTextContent('Learned');

    const backlog = screen.getByTestId('pile-backlog');
    expect(backlog).toHaveTextContent('1');
    expect(backlog).toHaveTextContent('Backlog');
  });

  it('pile doorways link to the correct routes', async () => {
    renderWithProviders(<DashboardPage />);
    await waitFor(() => expect(screen.getByTestId('dashboard-page')).toBeInTheDocument());

    const links = screen.getAllByRole('link');
    const byHref = (href: string) => links.find((l) => l.getAttribute('href') === href);
    expect(byHref('/learn')).toBeInTheDocument();
    expect(byHref('/review')).toBeInTheDocument();
    expect(byHref('/backlog')).toBeInTheDocument();
  });

  it('shows current group focus for the in-progress group', async () => {
    renderWithProviders(<DashboardPage />);
    await waitFor(() => expect(screen.getByTestId('dashboard-page')).toBeInTheDocument());

    // Group 1 is the current (introduced 3 < total 5)
    await waitFor(() =>
      expect(screen.getByTestId('current-group-section')).toBeInTheDocument(),
    );
    expect(screen.getByTestId('current-group-card-1')).toBeInTheDocument();
    expect(screen.getByTestId('current-group-learned')).toBeInTheDocument(); // learned = 3 - 0 = 3
    expect(screen.getByTestId('current-group-remaining')).toHaveTextContent('2 remaining');
  });

  it('renders the group-wise table with all groups', async () => {
    renderWithProviders(<DashboardPage />);
    await waitFor(() => expect(screen.getByTestId('group-table')).toBeInTheDocument());

    const table = screen.getByTestId('group-table');
    expect(table).toHaveTextContent('Group 1');
    expect(table).toHaveTextContent('Group 2');
  });

  it('renders plan status section', async () => {
    renderWithProviders(<DashboardPage />);
    await waitFor(() =>
      expect(screen.getByTestId('dashboard-plan-status')).toBeInTheDocument(),
    );
    expect(screen.getByTestId('stat-introduced')).toHaveTextContent('4 / 9');
    // Pacing-pressure tiles (Expected today / Behind by) were removed by design.
    expect(screen.queryByTestId('stat-drift')).not.toBeInTheDocument();
  });

  it('renders accuracy stat tiles', async () => {
    renderWithProviders(<DashboardPage />);
    await waitFor(() => expect(screen.getByTestId('stat-recent-accuracy')).toBeInTheDocument());
    expect(screen.getByTestId('stat-recent-accuracy')).toHaveTextContent('90%');
    expect(screen.getByTestId('stat-overall-accuracy')).toHaveTextContent('80%');
    expect(screen.getByTestId('stat-retention')).toHaveTextContent('87%');
  });

  it('shows a backend-unavailable state on network error', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('down')));
    renderWithProviders(<DashboardPage />);
    await waitFor(() =>
      expect(screen.getByTestId('backend-unavailable')).toBeInTheDocument(),
    );
  });

  it('shows an error state on API error', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(jsonResponse({ title: 'Server error', status: 500 }, 500)),
    );
    renderWithProviders(<DashboardPage />);
    await waitFor(() => expect(screen.getByTestId('error-state')).toBeInTheDocument());
  });

  it('group table shows Learned=introduced-backlog, Done, Backlog, Total', async () => {
    renderWithProviders(<DashboardPage />);
    await waitFor(() => expect(screen.getByTestId('group-table')).toBeInTheDocument());

    // Group 2: introduced=1, backlog=1 → Learned=0, Done=0, Backlog=1, Total=4
    const row2 = screen.getByTestId('group-row-2');
    const cells = Array.from(row2.querySelectorAll('td'));
    expect(cells.at(0)?.textContent).toBe('0'); // Learned = 1 - 1 = 0
    expect(cells.at(1)?.textContent).toBe('0'); // Done
    expect(cells.at(2)?.textContent).toBe('1'); // Backlog
    expect(cells.at(3)?.textContent).toBe('4'); // Total
  });

  it('shows current-group-empty when no group data', async () => {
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
});
