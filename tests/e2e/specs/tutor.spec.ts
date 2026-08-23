import { expect, test } from '@playwright/test';
import {
  advanceClock,
  freshStart,
  learnCurrentWord,
  screenshotPath,
  submitUnderstanding,
  waitForBackendOnline,
} from './helpers';

/**
 * P4-007 / M4: the optional "go deeper" tutor panel and its graceful fallback.
 *
 * The E2E backend runs with NO generation tutor model configured (only the
 * deterministic test judge), so the tutor-actions endpoint returns a graceful
 * `available: false` envelope. This is the "generation model unavailable" state
 * that must never block the core judge-driven study flow.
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

  // Ask for an explanation; with no generation model configured the panel falls back.
  await page.getByTestId('tutor-action-explain').click();
  const fallback = page.getByTestId('tutor-fallback');
  await expect(fallback).toBeVisible();
  await expect(fallback).toContainText(/unavailable/i);
  // The action button remains usable (not stuck disabled) — study isn't blocked.
  await expect(page.getByTestId('tutor-action-explain')).toBeEnabled();

  await page.screenshot({ path: screenshotPath('tutor-fallback.png'), fullPage: true });
});

test('generation tutor being down never blocks the reveal-first learn flow', async ({
  page,
  request,
}) => {
  // Full learn flow while the generation tutor is unavailable (no judge grading
  // on Learn — reveal-first: show-word → WordReveal → mark-learned).
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await learnCurrentWord(page);

  // Confirm the review actually persisted (Not Done dropped from 8 → 7).
  await page.goto('/');
  await expect(page.getByRole('link', { name: /Not Done/ })).toContainText('7');

  // And a due review still works with the generation tutor down (judge still grades).
  await advanceClock(request, 365 * 24 * 60 * 60);
  await page.goto('/review');
  await submitUnderstanding(page);
  await expect(page.getByTestId('judge-verdict')).toBeVisible();
});
