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

/** A generic understanding with broad token overlap (grades good/easy under the test judge). */
export const GENERIC_GOOD_UNDERSTANDING =
  'to become less intense or widespread and reduce in degree or amount';

/**
 * Complete one blind-recall study step on the current /learn or /review page:
 * type an understanding, submit, and wait for the judge verdict. Returns once
 * the verdict is shown.
 */
export async function submitUnderstanding(
  page: Page,
  understanding: string = GENERIC_GOOD_UNDERSTANDING,
): Promise<void> {
  await page.getByRole('textbox', { name: /what (do you think this word|does this word) mean/i }).fill(understanding);
  const submit = page.getByTestId('submit-understanding');
  await submit.scrollIntoViewIfNeeded();
  await submit.click();
  await page.getByTestId('judge-verdict').waitFor({ timeout: 15_000 });
}
