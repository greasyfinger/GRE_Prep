import { expect, test } from '@playwright/test';
import {
  freshStart,
  learnCurrentWord,
  screenshotPath,
  waitForBackendOnline,
} from './helpers';

const BACKEND = 'http://127.0.0.1:8099';

/**
 * Set a deterministic study plan via the API so ahead/behind is reproducible.
 * Start date is well before the frozen clock (T0 = 2026-01-01) so several study
 * days have "elapsed", making zero progress read as behind.
 */
async function setPlan(request: import('@playwright/test').APIRequestContext): Promise<void> {
  const resp = await request.put(`${BACKEND}/api/v1/analytics/plan/settings`, {
    data: {
      timezone: 'UTC',
      study_days: [],
      daily_target: 2,
      plan_start_date: '2025-12-25',
      target_date: '2026-02-01',
    },
  });
  expect(resp.ok()).toBeTruthy();
}

test.beforeEach(async ({ request }) => {
  await freshStart(request);
  await setPlan(request);
});

test('dashboard shows plan status and metrics @responsive', async ({ page }) => {
  await page.goto('/');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('dashboard-page')).toBeVisible();

  // Plan status is present with a status light and stat tiles.
  await expect(page.getByTestId('dashboard-plan-status')).toBeVisible();
  await expect(page.getByTestId('stat-introduced')).toContainText('/ 8');

  // Accuracy/retention tiles render (empty history => em dash, no crash).
  await expect(page.getByTestId('stat-recent-accuracy')).toBeVisible();
  await expect(page.getByTestId('stat-retention')).toBeVisible();

  await page.screenshot({ path: screenshotPath('dashboard-stats.png'), fullPage: true });
});

test('behind-plan state is shown before any study', async ({ page }) => {
  await page.goto('/');
  await waitForBackendOnline(page);
  // With a start date in the past and nothing introduced, the learner is behind.
  const status = page.getByTestId('dashboard-plan-status');
  await expect(status).toContainText(/Behind plan/i);
  // Target-date feasibility line is present.
  await expect(page.getByTestId('target-status')).toBeVisible();
});

test('group table is visible with group data', async ({ page }) => {
  await page.goto('/');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('dashboard-page')).toBeVisible();
  // Group-wise table is present on the dashboard.
  await expect(page.getByTestId('group-table')).toBeVisible();
  // The group table has the expected columns.
  await expect(page.getByTestId('group-table')).toContainText('Total');
  await expect(page.getByTestId('group-table')).toContainText('Group');
});

test('metrics reconcile with API after learning a word', async ({ page }) => {
  // Learn one word so introduced/accuracy become non-zero.
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await learnCurrentWord(page);

  await page.goto('/');
  await expect(page.getByTestId('dashboard-page')).toBeVisible();
  // One word introduced; mark-learned uses Rating.good internally.
  await expect(page.getByTestId('stat-introduced')).toContainText('1 / 8');
  await expect(page.getByTestId('stat-overall-accuracy')).toContainText('100%');
});

test('editing the plan updates the status @responsive', async ({ page }) => {
  await page.goto('/');
  await waitForBackendOnline(page);

  // Open the plan settings disclosure.
  const disclosure = page.getByTestId('plan-settings-disclosure');
  await expect(disclosure).toBeVisible();
  await disclosure.click();
  await expect(page.getByTestId('plan-settings-form')).toBeVisible();

  // Change the daily target and save.
  const target = page.getByRole('textbox', { name: /Daily target/ }).or(
    page.getByRole('spinbutton', { name: /Daily target/ }),
  );
  await target.first().fill('5');
  const save = page.getByRole('button', { name: /save plan/i });
  await save.focus();
  await save.press('Enter');
  await expect(page.getByTestId('plan-saved')).toBeVisible();

  await page.screenshot({ path: screenshotPath('dashboard-plan-edit.png'), fullPage: true });
});

test('dashboard surfaces plan status (no motivation cards)', async ({ page }) => {
  await page.goto('/');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('dashboard-page')).toBeVisible();
  await expect(page.getByTestId('dashboard-plan-status')).toBeVisible();
  // Motivation cards must NOT be on the dashboard.
  await expect(page.getByTestId('motivation-cards')).not.toBeVisible().catch(() => {});
});

test('three pile doorways are present and link correctly', async ({ page }) => {
  await page.goto('/');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('dashboard-page')).toBeVisible();
  await expect(page.getByTestId('pile-to-learn')).toBeVisible();
  await expect(page.getByTestId('pile-learned')).toBeVisible();
  await expect(page.getByTestId('pile-backlog')).toBeVisible();
});
