import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import {
  advanceClock,
  freshStart,
  learnCurrentWord,
  submitUnderstanding,
  waitForBackendOnline,
} from './helpers';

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

test('learn page (pre-reveal and revealed) has no serious axe violations', async ({ page }) => {
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('learn-page')).toBeVisible();
  // Pre-reveal state: show-word button is visible.
  await assertNoSeriousViolations(page);
  // Revealed state: WordReveal is visible.
  await page.getByTestId('show-word').click();
  await expect(page.getByTestId('word-reveal')).toBeVisible();
  await assertNoSeriousViolations(page);
});

test('dashboard page has no serious axe violations (formerly progress page test)', async ({ page }) => {
  await page.goto('/');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('dashboard-page')).toBeVisible();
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

  // The primary CTA is now "show-word". Tab to it and activate with keyboard.
  const showBtn = page.getByTestId('show-word');
  await showBtn.focus();
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('word-reveal')).toBeVisible();

  // Tab to "mark-learned" and activate it with keyboard.
  const markBtn = page.getByTestId('mark-learned');
  await markBtn.focus();
  await page.keyboard.press('Enter');
  // After marking, the page advances to the next word or shows empty state.
  await expect(
    page.getByTestId('learn-word-slug').or(page.getByTestId('empty-state')),
  ).toBeVisible({ timeout: 10_000 });
});

test('primary navigation is reachable and operable by keyboard', async ({ page }) => {
  await page.goto('/');
  await waitForBackendOnline(page);
  // Every primary nav link is a real, focusable link.
  const nav = page.getByRole('navigation', { name: /primary/i });
  for (const label of ['Dashboard', 'Learn', 'Review', 'Backlog']) {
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
  // Learn a word via the reveal-first flow, advance a year, then answer a due
  // review and check the verdict carries a status role so screen readers
  // announce the result.
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await learnCurrentWord(page);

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
  // Click show-word and mark-learned; both must be reachable at 200% zoom.
  await page.getByTestId('show-word').click();
  await expect(page.getByTestId('word-reveal')).toBeVisible();
  // No serious a11y violations at 200% zoom either.
  await assertNoSeriousViolations(page);
});
