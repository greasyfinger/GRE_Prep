import { expect, test } from '@playwright/test';
import { freshStart, screenshotPath, setClock, waitForBackendOnline } from './helpers';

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

test('progress page shows plan status and metrics @responsive', async ({ page }) => {
  await page.goto('/progress');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('progress-page')).toBeVisible();

  // Plan status is present with a status light and stat tiles.
  await expect(page.getByTestId('plan-status')).toBeVisible();
  await expect(page.getByTestId('stat-introduced')).toContainText('/ 8');

  // Accuracy/retention tiles render (empty history => em dash, no crash).
  await expect(page.getByTestId('stat-recent-accuracy')).toBeVisible();
  await expect(page.getByTestId('stat-retention')).toBeVisible();

  await page.screenshot({ path: screenshotPath('progress-empty.png'), fullPage: true });
});

test('behind-plan state is shown before any study', async ({ page }) => {
  await page.goto('/progress');
  await waitForBackendOnline(page);
  // With a start date in the past and nothing introduced, the learner is behind.
  const status = page.getByTestId('plan-status');
  await expect(status).toContainText(/Behind plan/i);
  // Target-date feasibility line is present.
  await expect(page.getByTestId('target-status')).toBeVisible();
});

test('charts expose text-alternative tables', async ({ page }) => {
  await page.goto('/progress');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('progress-page')).toBeVisible();
  // Confidence and group-completion charts each ship a data table.
  await expect(page.getByTestId('confidence-chart-table')).toBeVisible();
  await expect(page.getByTestId('group-chart-table')).toBeVisible();
  // The group table conveys the catalog totals as text.
  await expect(page.getByTestId('group-chart-table')).toContainText('Total');
});

test('motivation card shows sourced provenance', async ({ page }) => {
  await page.goto('/progress');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('motivation-cards')).toBeVisible();
  // The first-party progress card is always present.
  await expect(page.getByTestId('motivation-card-progress')).toBeVisible();
  // The e2e catalog is enriched, so a sourced word-origin card appears with
  // its attribution badge.
  const sourced = page.getByTestId('motivation-card-sourced');
  await expect(sourced).toBeVisible();
  await expect(sourced.getByTestId('source-attribution')).toBeVisible();
});

test('metrics reconcile with API after learning a word', async ({ page }) => {
  // Learn one word so introduced/accuracy become non-zero.
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await page.getByTestId('reveal-button').click();
  await expect(page.getByTestId('word-reveal')).toBeVisible();
  await page.keyboard.press('3'); // Good
  await expect(page.getByTestId('recall-input')).toBeVisible();

  await page.goto('/progress');
  await expect(page.getByTestId('progress-page')).toBeVisible();
  // One word introduced; overall accuracy 100% (single Good rating).
  await expect(page.getByTestId('stat-introduced')).toContainText('1 / 8');
  await expect(page.getByTestId('stat-overall-accuracy')).toContainText('100%');
});

test('editing the plan updates the status @responsive', async ({ page }) => {
  await page.goto('/progress');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('plan-settings-form')).toBeVisible();

  // Change the daily target and save. Activate the submit button via the
  // keyboard: it is a required accessibility path, and it avoids a Playwright
  // pointer-occlusion false positive with Spectrum's transparent field
  // wrappers (a real mouse click lands on the fully-visible button fine).
  const target = page.getByRole('textbox', { name: /Daily target/ }).or(
    page.getByRole('spinbutton', { name: /Daily target/ }),
  );
  await target.first().fill('5');
  const save = page.getByRole('button', { name: /save plan/i });
  await save.focus();
  await save.press('Enter');
  await expect(page.getByTestId('plan-saved')).toBeVisible();

  await page.screenshot({ path: screenshotPath('progress-plan-edit.png'), fullPage: true });
});

test('dashboard surfaces the motivation card and plan status', async ({ page }) => {
  await page.goto('/');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('dashboard-page')).toBeVisible();
  await expect(page.getByTestId('dashboard-plan-status')).toBeVisible();
  await expect(page.getByTestId('motivation-cards')).toBeVisible();
});
