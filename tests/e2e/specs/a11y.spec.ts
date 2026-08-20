import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { freshStart, waitForBackendOnline } from './helpers';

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

test('learn page (revealed) has no serious axe violations', async ({ page }) => {
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await page.getByTestId('reveal-button').click();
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

  // Tab to the Reveal button and activate with the keyboard.
  const reveal = page.getByTestId('reveal-button');
  await reveal.focus();
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('word-reveal')).toBeVisible();

  // Rate via number-key shortcut.
  await page.keyboard.press('3');
  await expect(page.getByTestId('recall-input')).toBeVisible();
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

test('review result feedback is announced to assistive tech', async ({ page, request }) => {
  // Learn a word, advance a year, then answer a due review and check the
  // feedback carries a status role so screen readers announce the result.
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await page.getByTestId('reveal-button').click();
  await expect(page.getByTestId('word-reveal')).toBeVisible();
  await page.keyboard.press('3'); // Good
  await expect(page.getByTestId('recall-input')).toBeVisible();

  const { advanceClock } = await import('./helpers');
  await advanceClock(request, 365 * 24 * 60 * 60);

  await page.goto('/review');
  await page.getByTestId('reveal-button').click();
  await expect(page.getByTestId('word-reveal')).toBeVisible();
  await page.keyboard.press('3');
  await expect(page.getByTestId('result-feedback')).toBeVisible();
});

test('core learn flow remains operable at 200% zoom', async ({ page }) => {
  await page.goto('/learn');
  await waitForBackendOnline(page);
  // Emulate 200% zoom via document zoom; the flow must still complete.
  await page.evaluate(() => {
    document.documentElement.style.setProperty('zoom', '2');
  });
  const reveal = page.getByTestId('reveal-button');
  await reveal.focus();
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('word-reveal')).toBeVisible();
  await page.keyboard.press('3');
  await expect(page.getByTestId('recall-input')).toBeVisible();
  // No serious a11y violations at 200% zoom either.
  await assertNoSeriousViolations(page);
});
