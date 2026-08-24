import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import { renderWithProviders } from '../../test/renderWithProviders';
import { ProgressPage } from './ProgressPage';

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
    { group_number: 1, total: 50, introduced: 30, done: 10, introduced_fraction: 0.6 },
    { group_number: 2, total: 50, introduced: 10, done: 2, introduced_fraction: 0.2 },
  ],
};

const MOTIVATION = [
  {
    kind: 'progress',
    headline: 'A short session gets you back on pace',
    body: 'Behind by 60 words.',
    generated: false,
    source_name: null,
    license: null,
    license_url: null,
    canonical_url: null,
    model_name: null,
  },
  {
    kind: 'sourced',
    headline: 'Word origin: abate',
    body: 'From Old French abatre.',
    generated: false,
    source_name: 'Wiktionary',
    license: 'CC BY-SA 4.0',
    license_url: 'https://creativecommons.org/licenses/by-sa/4.0/',
    canonical_url: 'https://en.wiktionary.org/wiki/abate',
    model_name: null,
  },
];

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
      return Promise.resolve(jsonResponse(overrides.motivation ?? MOTIVATION));
    }
    return Promise.resolve(jsonResponse({}, 404));
  });
}

describe('ProgressPage', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', routedFetch());
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('shows a loading state first', () => {
    vi.stubGlobal('fetch', vi.fn().mockReturnValue(new Promise(() => {})));
    renderWithProviders(<ProgressPage />);
    expect(screen.getByTestId('loading-state')).toBeInTheDocument();
  });

  it('renders the group grid as the top-level headline section', async () => {
    renderWithProviders(<ProgressPage />);
    await waitFor(() => expect(screen.getByTestId('progress-page')).toBeInTheDocument());

    // Group grid is present and shows both groups
    const gridSection = screen.getByTestId('group-grid-section');
    expect(gridSection).toBeInTheDocument();
    expect(screen.getByTestId('group-grid')).toBeInTheDocument();
    expect(screen.getByTestId('group-card-1')).toBeInTheDocument();
    expect(screen.getByTestId('group-card-2')).toBeInTheDocument();
  });

  it('shows per-group introduced and done figures', async () => {
    renderWithProviders(<ProgressPage />);
    await waitFor(() => expect(screen.getByTestId('progress-page')).toBeInTheDocument());

    // Group 1: 10 done (20%), 30 introduced (60%)
    expect(screen.getByTestId('group-card-1-done-label')).toHaveTextContent('Done 10 (20%)');
    expect(screen.getByTestId('group-card-1-intro-label')).toHaveTextContent('Introduced 30 (60%)');

    // Group 2: 2 done (4%), 10 introduced (20%)
    expect(screen.getByTestId('group-card-2-done-label')).toHaveTextContent('Done 2 (4%)');
    expect(screen.getByTestId('group-card-2-intro-label')).toHaveTextContent('Introduced 10 (20%)');
  });

  it('group grid has an accessible text table', async () => {
    renderWithProviders(<ProgressPage />);
    await waitFor(() => expect(screen.getByTestId('progress-page')).toBeInTheDocument());
    const table = screen.getByTestId('group-grid-table');
    expect(table.tagName).toBe('TABLE');
    expect(table).toHaveTextContent('Group 1');
    expect(table).toHaveTextContent('Group 2');
  });

  it('renders plan status reconciling with the API', async () => {
    renderWithProviders(<ProgressPage />);
    await waitFor(() => expect(screen.getByTestId('progress-page')).toBeInTheDocument());
    const planStatus = screen.getByTestId('plan-status');
    expect(planStatus).toHaveTextContent('Behind plan');
    expect(screen.getByTestId('stat-introduced')).toHaveTextContent('40 / 100');
    expect(screen.getByTestId('stat-drift')).toHaveTextContent('60 words');
    expect(screen.getByTestId('target-status')).toHaveTextContent(/on track to meet it/i);
  });

  it('renders accuracy and retention metrics', async () => {
    renderWithProviders(<ProgressPage />);
    await waitFor(() => expect(screen.getByTestId('progress-page')).toBeInTheDocument());
    expect(screen.getByTestId('stat-recent-accuracy')).toHaveTextContent('90%');
    expect(screen.getByTestId('stat-overall-accuracy')).toHaveTextContent('80%');
    expect(screen.getByTestId('stat-retention')).toHaveTextContent('87%');
  });

  it('confidence chart has a text-alternative table', async () => {
    renderWithProviders(<ProgressPage />);
    await waitFor(() => expect(screen.getByTestId('progress-page')).toBeInTheDocument());
    const table = screen.getByTestId('confidence-chart-table');
    expect(table.tagName).toBe('TABLE');
    expect(table).toHaveTextContent('high');
    expect(table).toHaveTextContent('20');
  });

  it('weak words and confusion pairs are inside disclosures (reachable but de-emphasized)', async () => {
    renderWithProviders(<ProgressPage />);
    await waitFor(() => expect(screen.getByTestId('progress-page')).toBeInTheDocument());

    // The disclosure wrappers are present
    expect(screen.getByTestId('weak-words-disclosure')).toBeInTheDocument();
    expect(screen.getByTestId('confusion-pairs-disclosure')).toBeInTheDocument();

    // The content is still in the DOM (accessible via disclosure)
    expect(screen.getByTestId('weak-words-table')).toHaveTextContent('abate');
    expect(screen.getByTestId('confusion-pairs')).toHaveTextContent('cogent');
  });

  it('shows motivation cards with provenance labels', async () => {
    renderWithProviders(<ProgressPage />);
    await waitFor(() => expect(screen.getByTestId('progress-page')).toBeInTheDocument());
    // Progress card labeled as first-party.
    expect(screen.getByTestId('motivation-card-progress')).toHaveTextContent('Your progress');
    // Sourced card carries attribution.
    const sourced = screen.getByTestId('motivation-card-sourced');
    expect(sourced).toHaveTextContent(/Wiktionary/);
  });

  it('shows a backend-unavailable state on network error', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('down')));
    renderWithProviders(<ProgressPage />);
    await waitFor(() => expect(screen.getByTestId('backend-unavailable')).toBeInTheDocument());
  });

  it('shows empty states for no weak words / no confusion pairs', async () => {
    vi.stubGlobal(
      'fetch',
      routedFetch({ metrics: { ...METRICS, weak_words: [], confusion_pairs: [] } }),
    );
    renderWithProviders(<ProgressPage />);
    await waitFor(() => expect(screen.getByTestId('progress-page')).toBeInTheDocument());
    expect(screen.getByTestId('weak-words-empty')).toBeInTheDocument();
    expect(screen.getByTestId('confusion-empty')).toBeInTheDocument();
  });

  it('shows empty group grid state when group_completion is empty', async () => {
    vi.stubGlobal(
      'fetch',
      routedFetch({ metrics: { ...METRICS, group_completion: [] } }),
    );
    renderWithProviders(<ProgressPage />);
    await waitFor(() => expect(screen.getByTestId('progress-page')).toBeInTheDocument());
    expect(screen.getByTestId('group-grid-empty')).toBeInTheDocument();
  });
});
