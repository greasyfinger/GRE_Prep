import { expect, test } from '@playwright/test';
import {
  advanceClock,
  freshStart,
  learnCurrentWord,
  screenshotPath,
  submitUnderstanding,
  waitForBackendOnline,
} from './helpers';

// The e2e backend runs with GRE_ENABLE_TEST_JUDGE=1: a deterministic judge that
// grades the typed understanding by token overlap with the curated definition.
// The queue serves fixture words in group/id order, so the first new word is
// "abate" ("to become less intense or widespread; to reduce in degree").
//
// NOTE: The Learn page is now REVEAL-FIRST — there is no judge grading on Learn.
// The judge is only used in Review. submitUnderstanding() is Review-only.
const ABATE_GOOD = 'to become less intense or widespread and reduce in degree';
const CLEARLY_WRONG = 'zzz nonsense unrelated qwerty';

test.beforeEach(async ({ request }) => {
  await freshStart(request);
});

test('fresh dashboard shows all words in Not Done @responsive', async ({ page }) => {
  await page.goto('/');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('dashboard-page')).toBeVisible();

  const notDone = page.getByRole('link', { name: /Not Done/ });
  await expect(notDone).toContainText('8');
  await expect(page.getByRole('link', { name: /Revision/ })).toContainText('0');

  await page.screenshot({ path: screenshotPath('dashboard-fresh.png'), fullPage: true });
});

test('learn a word via the reveal-first flow (show-word → mark-learned)', async ({ page }) => {
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('learn-page')).toBeVisible();

  // The word slug is shown before any reveal; no judge textbox visible yet.
  await expect(page.getByTestId('learn-word-slug')).toBeVisible();
  // There must be NO judge-grading textbox on the Learn page.
  await expect(
    page.getByRole('textbox', { name: /what does this word mean/i }),
  ).toHaveCount(0);

  // The "show-word" button is the primary CTA; click it to reveal the definition.
  const showBtn = page.getByTestId('show-word');
  await expect(showBtn).toBeVisible();
  await page.screenshot({ path: screenshotPath('learn-pre-reveal.png'), fullPage: true });
  await showBtn.click();

  // WordReveal appears with source attribution.
  await expect(page.getByTestId('word-reveal')).toBeVisible();
  await expect(page.getByText(/Imported ·/).first()).toBeVisible();
  await page.screenshot({ path: screenshotPath('learn-revealed.png'), fullPage: true });

  // Mark as learned advances to the next new word.
  const markBtn = page.getByTestId('mark-learned');
  await expect(markBtn).toBeVisible();
  await markBtn.click();

  // After marking, the page either shows the next word slug or the empty state.
  await expect(
    page.getByTestId('learn-word-slug').or(page.getByTestId('empty-state')),
  ).toBeVisible({ timeout: 10_000 });

  // Back on the dashboard, Not Done dropped by one (the word entered Learned).
  await page.goto('/');
  await expect(page.getByRole('link', { name: /Not Done/ })).toContainText('7');
});

test('due review with a correct understanding advances the schedule', async ({ page, request }) => {
  // Use the new reveal-first Learn flow to introduce 'abate'.
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await learnCurrentWord(page);

  // Advance a year so the learned card is unambiguously due.
  await advanceClock(request, 365 * 24 * 60 * 60);

  await page.goto('/review');
  await expect(page.getByTestId('review-page')).toBeVisible();
  await page.getByRole('textbox', { name: /what does this word mean/i }).fill(ABATE_GOOD);
  await page.getByTestId('submit-understanding').click();

  const verdict = page.getByTestId('judge-verdict');
  await expect(verdict).toBeVisible();
  // A strong overlap grades good or easy (never again).
  await expect(verdict).not.toHaveAttribute('data-grade', 'again');
  await page.screenshot({ path: screenshotPath('review-correct.png'), fullPage: true });
});

test('due review with a wrong understanding enters relearning', async ({ page, request }) => {
  // Introduce 'abate' via the reveal-first Learn flow.
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await learnCurrentWord(page);

  await advanceClock(request, 365 * 24 * 60 * 60);

  await page.goto('/review');
  await page.getByRole('textbox', { name: /what does this word mean/i }).fill(CLEARLY_WRONG);
  await page.getByTestId('submit-understanding').click();

  const verdict = page.getByTestId('judge-verdict');
  await expect(verdict).toBeVisible();
  await expect(verdict).toHaveAttribute('data-grade', 'again');
  // The correction is surfaced to the learner.
  await expect(page.getByTestId('judge-correction')).toBeVisible();
  await page.screenshot({ path: screenshotPath('review-relearning.png'), fullPage: true });
});

test('state persists across reload', async ({ page }) => {
  // Introduce 'abate' via the reveal-first Learn flow.
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await learnCurrentWord(page);

  // Reload the app entirely; the count reflects the persisted review.
  await page.goto('/');
  await page.reload();
  await waitForBackendOnline(page);
  await expect(page.getByRole('link', { name: /Not Done/ })).toContainText('7');
});
