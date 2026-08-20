import { expect, test } from '@playwright/test';
import { advanceClock, freshStart, screenshotPath, waitForBackendOnline } from './helpers';

test.beforeEach(async ({ request }) => {
  await freshStart(request);
});

test('fresh dashboard shows all words in Not Done @responsive', async ({ page }) => {
  await page.goto('/');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('dashboard-page')).toBeVisible();

  // Not Done card reflects the seeded catalog (8 fixture words).
  const notDone = page.getByRole('link', { name: /Not Done/ });
  await expect(notDone).toContainText('8');
  await expect(page.getByRole('link', { name: /Revision/ })).toContainText('0');

  await page.screenshot({ path: screenshotPath('dashboard-fresh.png'), fullPage: true });
});

test('learn a new word and rate it', async ({ page }) => {
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('learn-page')).toBeVisible();

  // Reveal, then rate Good via keyboard (also validates keyboard operability).
  await page.getByTestId('reveal-button').click();
  await expect(page.getByTestId('word-reveal')).toBeVisible();
  // Source attribution is visible on the revealed definition.
  await expect(page.getByText(/Imported ·/).first()).toBeVisible();
  await page.screenshot({ path: screenshotPath('learn-revealed.png'), fullPage: true });

  await page.keyboard.press('3'); // Good
  await expect(page.getByTestId('recall-input')).toBeVisible();

  // Back on the dashboard, Not Done dropped by one.
  await page.goto('/');
  await expect(page.getByRole('link', { name: /Not Done/ })).toContainText('7');
});

test('due review answered correctly', async ({ page, request }) => {
  // Learn a word first.
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await page.getByTestId('reveal-button').click();
  await expect(page.getByTestId('word-reveal')).toBeVisible();
  await page.keyboard.press('3'); // Good
  await expect(page.getByTestId('recall-input')).toBeVisible(); // advanced to next

  // Advance the clock a year so the learned card is unambiguously due.
  await advanceClock(request, 365 * 24 * 60 * 60);

  await page.goto('/review');
  await expect(page.getByTestId('review-page')).toBeVisible();
  await page.getByTestId('reveal-button').click();
  await expect(page.getByTestId('word-reveal')).toBeVisible();
  await page.keyboard.press('3'); // Good

  const feedback = page.getByTestId('result-feedback');
  await expect(feedback).toBeVisible();
  await expect(feedback).toContainText(/Correct/);
  await page.screenshot({ path: screenshotPath('review-correct.png'), fullPage: true });
});

test('due review answered incorrectly enters relearning', async ({ page, request }) => {
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await page.getByTestId('reveal-button').click();
  await expect(page.getByTestId('word-reveal')).toBeVisible();
  // Rate Easy to graduate quickly (keyboard).
  await page.keyboard.press('4'); // Easy
  await expect(page.getByTestId('recall-input')).toBeVisible();

  // Advance a year so the card is unambiguously due for review.
  await advanceClock(request, 365 * 24 * 60 * 60);

  await page.goto('/review');
  await page.getByTestId('reveal-button').click();
  await expect(page.getByTestId('word-reveal')).toBeVisible();
  // Rate Again (incorrect) via keyboard.
  await page.keyboard.press('1'); // Again

  const feedback = page.getByTestId('result-feedback');
  await expect(feedback).toBeVisible();
  await expect(feedback).toHaveAttribute('data-state', 'relearning');
  await page.screenshot({ path: screenshotPath('review-relearning.png'), fullPage: true });
});

test('state persists across reload', async ({ page }) => {
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await page.getByTestId('reveal-button').click();
  await expect(page.getByTestId('word-reveal')).toBeVisible();
  await page.keyboard.press('3'); // Good
  await expect(page.getByTestId('recall-input')).toBeVisible();

  // Reload the app entirely; the count reflects the persisted review.
  await page.goto('/');
  await page.reload();
  await waitForBackendOnline(page);
  await expect(page.getByRole('link', { name: /Not Done/ })).toContainText('7');
});
