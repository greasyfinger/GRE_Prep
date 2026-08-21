import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { freshStart, submitUnderstanding, waitForBackendOnline } from './helpers';

test.beforeEach(async ({ request }) => {
  await freshStart(request);
});

async function assertNoSeriousViolations(page: import('@playwright/test').Page) {
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa'])
    .analyze();
  const serious = results.violations.filter(
    (v) => v.impact === 'serious' || v.impact === 'critical',
  );
  expect(
    serious,
    `serious/critical axe violations: ${JSON.stringify(
      serious.map((v) => ({ id: v.id, nodes: v.nodes.length })),
      null,
      2,
    )}`,
  ).toEqual([]);
}

test('dashboard has no serious axe violations', async ({ page }) => {
  await page.goto('/');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('dashboard-page')).toBeVisible();
  await assertNoSeriousViolations(page);
});

test('pile listing has no serious axe violations', async ({ page }) => {
  await page.goto('/piles/not_done');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('pile-page-not_done')).toBeVisible();
  await assertNoSeriousViolations(page);
});

test('word detail (with sourced attribution) has no serious axe violations', async ({ page }) => {
  await page.goto('/words/abate');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('word-detail-page')).toBeVisible();
  await expect(page.getByTestId('etymology-section')).toBeVisible();
  await assertNoSeriousViolations(page);
});

test('learn page (graded) has no serious axe violations', async ({ page }) => {
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await submitUnderstanding(page);
  await expect(page.getByTestId('word-reveal')).toBeVisible();
  await assertNoSeriousViolations(page);
});

test('progress page has no serious axe violations', async ({ page }) => {
  await page.goto('/progress');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('progress-page')).toBeVisible();
  await assertNoSeriousViolations(page);
});

test('review page has no serious axe violations', async ({ page }) => {
  await page.goto('/review');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('review-page')).toBeVisible();
  await assertNoSeriousViolations(page);
});

test('core learn flow is keyboard-completable', async ({ page }) => {
  await page.goto('/learn');
  await waitForBackendOnline(page);

  // Type an understanding, then Tab to Submit and activate with the keyboard.
  const input = page.getByRole('textbox', { name: /what do you think this word mean/i });
  await input.focus();
  await page.keyboard.type('to become less intense or widespread and reduce in degree');
  await page.getByTestId('submit-understanding').focus();
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('judge-verdict')).toBeVisible();
  await expect(page.getByTestId('word-reveal')).toBeVisible();
});

test('primary navigation is reachable and operable by keyboard', async ({ page }) => {
  await page.goto('/');
  await waitForBackendOnline(page);
  // Every primary nav link is a real, focusable link.
  const nav = page.getByRole('navigation', { name: /primary/i });
  for (const label of ['Dashboard', 'Learn', 'Review', 'Progress']) {
    const link = nav.getByRole('link', { name: label });
    await link.focus();
    await expect(link).toBeFocused();
  }
});

test('backend status is announced via a live status role', async ({ page }) => {
  await page.goto('/');
  // The status light exposes an accessible status role announcing connectivity.
  const status = page.getByRole('status', { name: /backend/i });
  await expect(status).toBeVisible();
  await expect(status).toHaveText(/online|connecting|offline/i);
});

test('judge verdict is announced to assistive tech', async ({ page, request }) => {
  // Learn a word, advance a year, then answer a due review and check the
  // verdict carries a status role so screen readers announce the result.
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await submitUnderstanding(page);

  const { advanceClock } = await import('./helpers');
  await advanceClock(request, 365 * 24 * 60 * 60);

  await page.goto('/review');
  await submitUnderstanding(page, 'zzz nonsense unrelated qwerty');
  await expect(page.getByTestId('judge-verdict')).toBeVisible();
  // The correction is exposed via a live status region.
  await expect(page.getByTestId('judge-correction')).toHaveAttribute('role', 'status');
});

test('core learn flow remains operable at 200% zoom', async ({ page }, testInfo) => {
  // WCAG 1.4.10 reflow requires operability at 200% zoom down to a 320px CSS
  // floor. Emulating zoom:2 on the 390px mobile project yields ~195px (below
  // the WCAG floor and any supported width), so this reflow check runs on the
  // desktop project where 1440px/2 = 720px is a meaningful, supported width.
  test.skip(testInfo.project.name !== 'desktop', 'reflow check runs at desktop width');
  await page.goto('/learn');
  await waitForBackendOnline(page);
  // Emulate 200% zoom via document zoom; the flow must still complete.
  await page.evaluate(() => {
    document.documentElement.style.setProperty('zoom', '2');
  });
  await submitUnderstanding(page);
  await expect(page.getByTestId('word-reveal')).toBeVisible();
  // No serious a11y violations at 200% zoom either.
  await assertNoSeriousViolations(page);
});
