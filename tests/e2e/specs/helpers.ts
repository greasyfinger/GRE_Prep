import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';
import { type APIRequestContext, type Page } from '@playwright/test';

const BACKEND = 'http://127.0.0.1:8099';

const HERE = dirname(fileURLToPath(import.meta.url));

/**
 * Stable directory for named checkpoint screenshots. Kept outside Playwright's
 * `outputDir` (which is wiped each run) so evidence persists across the
 * separate `test` and `test:a11y` invocations.
 */
export function screenshotPath(name: string): string {
  return resolve(HERE, '..', 'screenshots', name);
}

/** Reset the server clock to real time. */
export async function resetClock(request: APIRequestContext): Promise<void> {
  await request.post(`${BACKEND}/api/v1/testsupport/clock/reset`);
}

/** Freeze the server clock at a fixed instant (ISO 8601 with offset). */
export async function setClock(request: APIRequestContext, instant: string): Promise<void> {
  await request.post(`${BACKEND}/api/v1/testsupport/clock/set`, { data: { instant } });
}

/** Advance the server clock by N seconds. */
export async function advanceClock(request: APIRequestContext, seconds: number): Promise<void> {
  await request.post(`${BACKEND}/api/v1/testsupport/clock/advance`, { data: { seconds } });
}

/** Delete all learner progress so a test starts from a clean slate. */
export async function resetProgress(request: APIRequestContext): Promise<void> {
  await request.post(`${BACKEND}/api/v1/testsupport/reset-progress`);
}

/** Fixed base instant used across specs. */
export const T0 = '2026-01-01T12:00:00+00:00';

/** Prepare a deterministic starting state: clean progress + frozen clock. */
export async function freshStart(request: APIRequestContext): Promise<void> {
  await resetProgress(request);
  await setClock(request, T0);
}

/** Wait until the backend status light reports online. */
export async function waitForBackendOnline(page: Page): Promise<void> {
  await page.getByRole('status', { name: /backend online/i }).waitFor({ timeout: 15_000 });
}

/**
 * Complete the reveal-first Learn flow for the current word:
 * click "Show definition & details" (show-word), wait for WordReveal, then
 * click "Mark as learned" (mark-learned). Returns once the queue has advanced
 * (the page either shows the next new word or the empty state).
 *
 * This is the NEW learn flow — no judge grading on Learn.
 */
export async function learnCurrentWord(page: Page): Promise<void> {
  const showBtn = page.getByTestId('show-word');
  await showBtn.scrollIntoViewIfNeeded();
  await showBtn.click();
  // WordReveal must appear before marking as learned.
  await page.getByTestId('word-reveal').waitFor({ timeout: 15_000 });
  const markBtn = page.getByTestId('mark-learned');
  await markBtn.scrollIntoViewIfNeeded();
  await markBtn.click();
  // Wait for the mutation to complete: either the next word slug appears or
  // the empty state arrives (all new words exhausted).
  await page.waitForFunction(
    () =>
      document.querySelector('[data-testid="learn-word-slug"]') !== null ||
      document.querySelector('[data-testid="empty-state"]') !== null,
    { timeout: 15_000 },
  );
}

/** A generic understanding with broad token overlap (grades good/easy under the test judge). */
export const GENERIC_GOOD_UNDERSTANDING =
  'to become less intense or widespread and reduce in degree or amount';

/**
 * Complete one blind-recall study step on the current /review page:
 * type an understanding, submit, and wait for the judge verdict. Returns once
 * the verdict is shown.
 *
 * NOTE: This helper is ONLY valid on /review — the Learn page no longer has
 * a judge-graded submit step. For Learn, use learnCurrentWord().
 */
export async function submitUnderstanding(
  page: Page,
  understanding: string = GENERIC_GOOD_UNDERSTANDING,
): Promise<void> {
  await page.getByRole('textbox', { name: /what does this word mean/i }).fill(understanding);
  const submit = page.getByTestId('submit-understanding');
  await submit.scrollIntoViewIfNeeded();
  await submit.click();
  await page.getByTestId('judge-verdict').waitFor({ timeout: 15_000 });
}
