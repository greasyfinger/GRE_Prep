import { expect, test } from '@playwright/test';
import { freshStart, screenshotPath, waitForBackendOnline } from './helpers';

/**
 * P4-003: every displayed factual enrichment carries accessible source
 * attribution. The e2e backend seeds the catalog and enriches it from the
 * pinned Wiktionary/OEWN fixtures (see scripts/start-backend.sh).
 */

test.beforeEach(async ({ request }) => {
  await freshStart(request);
});

test('word detail shows sourced etymology attribution @responsive', async ({ page }) => {
  await page.goto('/words/abate');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('word-detail-page')).toBeVisible();

  // Etymology is present and attributed to Wiktionary under CC BY-SA. "abate"
  // has two English etymologies (verb + legal noun), so scope to the first.
  const etymology = page.getByTestId('etymology-section');
  await expect(etymology).toBeVisible();
  await expect(etymology.getByText(/Sourced · English Wiktionary/).first()).toBeVisible();

  // The license is a real, keyboard-focusable link to the license text.
  const licenseLink = etymology.getByRole('link', { name: /License: CC-BY-SA-4.0/ }).first();
  await expect(licenseLink).toBeVisible();
  await expect(licenseLink).toHaveAttribute(
    'href',
    'https://creativecommons.org/licenses/by-sa/4.0/',
  );

  await page.screenshot({ path: screenshotPath('word-attribution.png'), fullPage: true });
});

test('word detail shows OEWN lexical-relation attribution', async ({ page }) => {
  await page.goto('/words/abate');
  await waitForBackendOnline(page);

  const relations = page.getByTestId('relations-section');
  await expect(relations).toBeVisible();
  await expect(relations.getByText(/Synonyms:/)).toBeVisible();
  await expect(relations.getByText(/Sourced · Open English WordNet/).first()).toBeVisible();
});

test('pile listing links to an attributed word detail', async ({ page }) => {
  await page.goto('/piles/not_done');
  await waitForBackendOnline(page);
  // Follow a word link into detail. Use the cross-group entry "abate-2" whose
  // link href is unique (its visible text is "abate", shared with the group-1
  // entry, so target by href to stay unambiguous).
  await page.locator('a[href="/words/abate-2"]').click();
  await expect(page.getByTestId('word-detail-page')).toBeVisible();
  await expect(page.getByTestId('etymology-section')).toBeVisible();
});
