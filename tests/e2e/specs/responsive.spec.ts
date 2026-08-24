import { expect, test } from '@playwright/test';
import {
  freshStart,
  learnCurrentWord,
  screenshotPath,
  waitForBackendOnline,
} from './helpers';

/**
 * Responsive audit (P6-002). These run under both the desktop (1440x900) and
 * mobile (390x844) projects and assert the layout is usable at each width:
 * primary content renders, primary navigation is reachable, and pages do not
 * overflow horizontally (a common mobile-layout defect). Tagged @responsive so
 * `npm run test:responsive` selects them.
 */

test.beforeEach(async ({ request }) => {
  await freshStart(request);
});

/** Assert the document doesn't scroll horizontally (with a small tolerance). */
async function expectNoHorizontalOverflow(page: import('@playwright/test').Page) {
  const overflow = await page.evaluate(() => {
    const el = document.documentElement;
    return el.scrollWidth - el.clientWidth;
  });
  // Allow a couple of px for sub-pixel rounding / scrollbar gutters.
  expect(overflow, `horizontal overflow of ${overflow}px`).toBeLessThanOrEqual(2);
}

test('dashboard is usable without horizontal overflow @responsive', async ({ page }, testInfo) => {
  await page.goto('/');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('dashboard-page')).toBeVisible();
  await expect(page.getByRole('navigation', { name: /primary/i })).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await page.screenshot({
    path: screenshotPath(`responsive-dashboard-${testInfo.project.name}.png`),
    fullPage: true,
  });
});

test('dashboard plan settings are accessible without horizontal overflow @responsive', async ({
  page,
}, testInfo) => {
  await page.goto('/');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('dashboard-page')).toBeVisible();
  // Open plan settings disclosure first so the form is in the DOM.
  const disclosure = page.getByTestId('plan-settings-disclosure');
  await disclosure.click();
  await expect(page.getByTestId('plan-settings-form')).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await page.screenshot({
    path: screenshotPath(`responsive-dashboard-plan-${testInfo.project.name}.png`),
    fullPage: true,
  });
});

test('learn page is usable without horizontal overflow @responsive', async ({ page }) => {
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('learn-page')).toBeVisible();
  // Pre-reveal state (show-word visible, no definition yet) has no overflow.
  await expect(page.getByTestId('show-word')).toBeVisible();
  await expectNoHorizontalOverflow(page);
  // Nor does the revealed state (WordReveal + mark-learned).
  await page.getByTestId('show-word').click();
  await expect(page.getByTestId('word-reveal')).toBeVisible();
  await expectNoHorizontalOverflow(page);
});

test('pile listing is usable without horizontal overflow @responsive', async ({ page }) => {
  await page.goto('/piles/not_done');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('pile-page-not_done')).toBeVisible();
  await expectNoHorizontalOverflow(page);
});
