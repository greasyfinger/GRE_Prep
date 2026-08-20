import { expect, test } from '@playwright/test';
import { advanceClock, freshStart, screenshotPath, waitForBackendOnline } from './helpers';

/**
 * P4-007: the tutor panel and its graceful fallback.
 *
 * The E2E backend runs with NO tutor model configured, so the tutor endpoint
 * returns a graceful `available: false` envelope. This is exactly the
 * "model unavailable" state we must prove never blocks the core study flow.
 */

test.beforeEach(async ({ request }) => {
  await freshStart(request);
});

test('tutor panel shows a graceful fallback when the model is unavailable @responsive', async ({
  page,
}) => {
  await page.goto('/words/abate');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('tutor-panel')).toBeVisible();

  // Ask for an explanation; with no model configured the panel falls back.
  await page.getByTestId('tutor-action-explain').click();
  const fallback = page.getByTestId('tutor-fallback');
  await expect(fallback).toBeVisible();
  await expect(fallback).toContainText(/unavailable/i);
  // The action button remains usable (not stuck disabled) — study isn't blocked.
  await expect(page.getByTestId('tutor-action-explain')).toBeEnabled();

  await page.screenshot({ path: screenshotPath('tutor-fallback.png'), fullPage: true });
});

test('tutor being down never blocks learning and rating a word', async ({ page, request }) => {
  // Go through a full learn-and-rate flow while the tutor is unavailable.
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await page.getByTestId('reveal-button').click();
  await expect(page.getByTestId('word-reveal')).toBeVisible();

  // Rate the word — this must succeed regardless of tutor availability.
  await page.keyboard.press('3'); // Good
  await expect(page.getByTestId('recall-input')).toBeVisible(); // advanced to next word

  // Confirm the review actually persisted (Not Done dropped).
  await page.goto('/');
  await expect(page.getByRole('link', { name: /Not Done/ })).toContainText('7');

  // And a due review still works with the tutor down.
  await advanceClock(request, 365 * 24 * 60 * 60);
  await page.goto('/review');
  await page.getByTestId('reveal-button').click();
  await expect(page.getByTestId('word-reveal')).toBeVisible();
  await page.keyboard.press('3');
  await expect(page.getByTestId('result-feedback')).toBeVisible();
});
