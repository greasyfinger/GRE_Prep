import { expect, test } from '@playwright/test';
import { advanceClock, freshStart, screenshotPath, waitForBackendOnline } from './helpers';

// The e2e backend runs with GRE_ENABLE_TEST_JUDGE=1: a deterministic judge that
// grades the typed understanding by token overlap with the curated definition.
// The queue serves fixture words in group/id order, so the first new word is
// "abate" ("to become less intense or widespread; to reduce in degree").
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

test('learn a word by typing an understanding the judge grades (no self-score)', async ({
  page,
}) => {
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('learn-page')).toBeVisible();

  // Blind recall: type an understanding BEFORE any reveal. There is no
  // Again/Hard/Good/Easy self-score control anywhere in the flow.
  await expect(page.getByRole('textbox', { name: /what do you think this word mean/i })).toBeVisible();
  await expect(page.getByRole('group', { name: /rate/i })).toHaveCount(0);
  await page.getByRole('textbox', { name: /what (do you think this word|does this word) mean/i }).fill(ABATE_GOOD);
  await page.screenshot({ path: screenshotPath('learn-understanding.png'), fullPage: true });
  await page.getByTestId('submit-understanding').click();

  // The judge grades it, the verdict is shown (labelled generated) and the
  // definition is revealed with source attribution.
  await expect(page.getByTestId('judge-verdict')).toBeVisible();
  await expect(page.getByTestId('generated-label')).toBeVisible();
  await expect(page.getByTestId('word-reveal')).toBeVisible();
  await expect(page.getByText(/Imported ·/).first()).toBeVisible();
  await page.screenshot({ path: screenshotPath('learn-graded.png'), fullPage: true });

  // Back on the dashboard, Not Done dropped by one (the schedule advanced).
  await page.goto('/');
  await expect(page.getByRole('link', { name: /Not Done/ })).toContainText('7');
});

test('due review with a correct understanding advances the schedule', async ({ page, request }) => {
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await page.getByRole('textbox', { name: /what (do you think this word|does this word) mean/i }).fill(ABATE_GOOD);
  await page.getByTestId('submit-understanding').click();
  await expect(page.getByTestId('judge-verdict')).toBeVisible();

  // Advance a year so the learned card is unambiguously due.
  await advanceClock(request, 365 * 24 * 60 * 60);

  await page.goto('/review');
  await expect(page.getByTestId('review-page')).toBeVisible();
  await page.getByRole('textbox', { name: /what (do you think this word|does this word) mean/i }).fill(ABATE_GOOD);
  await page.getByTestId('submit-understanding').click();

  const verdict = page.getByTestId('judge-verdict');
  await expect(verdict).toBeVisible();
  // A strong overlap grades good or easy (never again).
  await expect(verdict).not.toHaveAttribute('data-grade', 'again');
  await page.screenshot({ path: screenshotPath('review-correct.png'), fullPage: true });
});

test('due review with a wrong understanding enters relearning', async ({ page, request }) => {
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await page.getByRole('textbox', { name: /what (do you think this word|does this word) mean/i }).fill(ABATE_GOOD);
  await page.getByTestId('submit-understanding').click();
  await expect(page.getByTestId('judge-verdict')).toBeVisible();

  await advanceClock(request, 365 * 24 * 60 * 60);

  await page.goto('/review');
  await page.getByRole('textbox', { name: /what (do you think this word|does this word) mean/i }).fill(CLEARLY_WRONG);
  await page.getByTestId('submit-understanding').click();

  const verdict = page.getByTestId('judge-verdict');
  await expect(verdict).toBeVisible();
  await expect(verdict).toHaveAttribute('data-grade', 'again');
  // The correction is surfaced to the learner.
  await expect(page.getByTestId('judge-correction')).toBeVisible();
  await page.screenshot({ path: screenshotPath('review-relearning.png'), fullPage: true });
});

test('state persists across reload', async ({ page }) => {
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await page.getByRole('textbox', { name: /what (do you think this word|does this word) mean/i }).fill(ABATE_GOOD);
  await page.getByTestId('submit-understanding').click();
  await expect(page.getByTestId('judge-verdict')).toBeVisible();

  // Reload the app entirely; the count reflects the persisted review.
  await page.goto('/');
  await page.reload();
  await waitForBackendOnline(page);
  await expect(page.getByRole('link', { name: /Not Done/ })).toContainText('7');
});
