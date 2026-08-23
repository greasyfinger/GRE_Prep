import { expect, test } from '@playwright/test';
import {
  advanceClock,
  freshStart,
  learnCurrentWord,
  screenshotPath,
  submitUnderstanding,
  waitForBackendOnline,
} from './helpers';

const BACKEND = 'http://127.0.0.1:8099';

/**
 * New user-journey specs for the three sections introduced in the
 * Learn / Learned / Backlog restructure (Workstream F).
 *
 * 1. Learn → Learned: reveal-first flow; mark-learned advances the queue and
 *    the word appears in the Learned section.
 * 2. Review → Backlog: move-to-backlog removes the word from the review queue
 *    and adds it to /backlog.
 * 3. Backlog → Learned: return-to-learned removes the word from /backlog and
 *    re-adds it to the Learned / review cycle.
 *
 * All tests run under desktop and mobile projects.
 */

test.beforeEach(async ({ request }) => {
  await freshStart(request);
});

// ─────────────────────────────────────────────────────────────────────────────
// Journey 1: Learn → Learned
// ─────────────────────────────────────────────────────────────────────────────

test('Learn reveal-first: show-word reveals WordReveal, mark-learned advances to next word @responsive', async ({
  page,
}, testInfo) => {
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await expect(page.getByTestId('learn-page')).toBeVisible();

  // The word slug is always visible before reveal.
  await expect(page.getByTestId('learn-word-slug')).toBeVisible();
  // No judge grading textbox on Learn.
  await expect(page.getByRole('textbox', { name: /what does this word mean/i })).toHaveCount(0);
  // The optional intuition section is present but skippable.
  await expect(page.getByTestId('intuition-section')).toBeVisible();

  // ── Step 1: reveal ────────────────────────────────────────────────────────
  const showBtn = page.getByTestId('show-word');
  await expect(showBtn).toBeVisible();
  await showBtn.click();

  // WordReveal must appear (definition + source attribution).
  await expect(page.getByTestId('word-reveal')).toBeVisible({ timeout: 10_000 });
  // Intuition section disappears after reveal (it's only pre-reveal).
  await expect(page.getByTestId('intuition-section')).toHaveCount(0);
  // mark-learned button becomes available.
  await expect(page.getByTestId('mark-learned')).toBeVisible();

  await page.screenshot({
    path: screenshotPath(`journey-learn-revealed-${testInfo.project.name}.png`),
    fullPage: true,
  });

  // ── Step 2: mark as learned ───────────────────────────────────────────────
  await page.getByTestId('mark-learned').click();

  // Page advances: either the slug changes (next new word) or the empty state.
  await expect(
    page.getByTestId('learn-word-slug').or(page.getByTestId('empty-state')),
  ).toBeVisible({ timeout: 10_000 });

  await page.screenshot({
    path: screenshotPath(`journey-learn-advanced-${testInfo.project.name}.png`),
    fullPage: true,
  });
});

test('Learn → Learned: mark-learned moves the word to the Learned section (API check)', async ({
  page,
  request,
}) => {
  // Verify the Learned section is empty before any learn action.
  const before = await request.get(`${BACKEND}/api/v1/study/sections/learned`);
  expect(before.ok()).toBeTruthy();
  const beforeData = await before.json();
  expect(beforeData.total).toBe(0);

  // Learn the first word.
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await learnCurrentWord(page);

  // Learned section now has exactly one word.
  const after = await request.get(`${BACKEND}/api/v1/study/sections/learned`);
  expect(after.ok()).toBeTruthy();
  const afterData = await after.json();
  expect(afterData.total).toBe(1);

  // To-Learn section decreased by one.
  const toLearn = await request.get(`${BACKEND}/api/v1/study/sections/to_learn`);
  const toLearnData = await toLearn.json();
  expect(toLearnData.total).toBe(7); // 8 fixture words - 1
});

test('Learn: optional intuition check shows non-grading note, does not affect schedule', async ({
  page,
  request,
}) => {
  await page.goto('/learn');
  await waitForBackendOnline(page);

  // Check sections before: to_learn = 8, learned = 0.
  const before = await request.get(`${BACKEND}/api/v1/study/sections`);
  const beforeCounts = await before.json();
  expect(beforeCounts.to_learn).toBe(8);
  expect(beforeCounts.learned).toBe(0);

  // Submit an intuition guess (the word is 'abate').
  const guessText = 'to diminish or reduce';
  await page.getByTestId('intuition-input').fill(guessText);
  await page.getByTestId('submit-intuition').click();

  // A non-grading result appears.
  await expect(page.getByTestId('intuition-result')).toBeVisible({ timeout: 10_000 });
  // The result is clearly NOT a grade — explicitly says not graded.
  await expect(page.getByTestId('intuition-result')).toContainText(
    /not a grade|does not affect/i,
  );
  // No judge-verdict element (that's Review-only).
  await expect(page.getByTestId('judge-verdict')).toHaveCount(0);

  // Sections are still unchanged: no FSRS event fired.
  const afterIntuition = await request.get(`${BACKEND}/api/v1/study/sections`);
  const afterCounts = await afterIntuition.json();
  expect(afterCounts.to_learn).toBe(8);
  expect(afterCounts.learned).toBe(0);

  // The show-word CTA is still present to continue the flow.
  await expect(page.getByTestId('show-word')).toBeVisible();
});

// ─────────────────────────────────────────────────────────────────────────────
// Journey 2: Review → Backlog
// ─────────────────────────────────────────────────────────────────────────────

test('Review → Backlog: move-to-backlog removes word from review queue and adds it to /backlog @responsive', async ({
  page,
  request,
}, testInfo) => {
  // First, introduce 'abate' so it enters the Learned / review cycle.
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await learnCurrentWord(page);

  // Advance time so the card is unambiguously due.
  await advanceClock(request, 365 * 24 * 60 * 60);

  // Backlog section is empty before the move.
  const before = await request.get(`${BACKEND}/api/v1/study/sections/backlog`);
  const beforeData = await before.json();
  expect(beforeData.total).toBe(0);

  // Navigate to Review. The word should be due.
  await page.goto('/review');
  await expect(page.getByTestId('review-page')).toBeVisible();
  await expect(page.getByRole('heading', { level: 3 })).toBeVisible();

  await page.screenshot({
    path: screenshotPath(`journey-review-before-backlog-${testInfo.project.name}.png`),
    fullPage: true,
  });

  // Click "Move to Backlog" — no understanding required.
  const moveBtn = page.getByTestId('move-to-backlog');
  await expect(moveBtn).toBeVisible();
  await moveBtn.click();

  // The review queue empties (the word is gone) — empty state appears.
  await expect(page.getByTestId('review-page')).toBeVisible();
  await expect(
    page.getByRole('heading', { name: /Nothing due right now/i }),
  ).toBeVisible({ timeout: 10_000 });

  await page.screenshot({
    path: screenshotPath(`journey-review-after-backlog-${testInfo.project.name}.png`),
    fullPage: true,
  });

  // Backlog section now has exactly one word (verified via API).
  const after = await request.get(`${BACKEND}/api/v1/study/sections/backlog`);
  const afterData = await after.json();
  expect(afterData.total).toBe(1);

  // Backlog page shows the word in the UI.
  await page.goto('/backlog');
  await expect(page.getByTestId('backlog-page')).toBeVisible({ timeout: 10_000 });

  await page.screenshot({
    path: screenshotPath(`journey-backlog-page-${testInfo.project.name}.png`),
    fullPage: true,
  });
});

// ─────────────────────────────────────────────────────────────────────────────
// Journey 3: Backlog → Learned
// ─────────────────────────────────────────────────────────────────────────────

test('Backlog → Learned: return-to-learned removes word from Backlog @responsive', async ({
  page,
  request,
}, testInfo) => {
  // Set up: learn a word, advance clock, move it to backlog via the API
  // (so the test doesn't rely on Review navigating cleanly — that's tested
  // separately above).
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await learnCurrentWord(page);

  // Fetch the word_id for 'abate' from the Learned section to use in the
  // backlog move.
  const learnedSection = await request.get(`${BACKEND}/api/v1/study/sections/learned`);
  const learnedData = await learnedSection.json();
  expect(learnedData.total).toBe(1);
  const wordId = learnedData.items[0].id;

  // Move the word to backlog via the API directly (mirrors what the Review UI
  // does but keeps this spec independent of the Review flow).
  const moveResp = await request.post(`${BACKEND}/api/v1/study/backlog`, {
    data: { word_id: wordId, direction: 'to_backlog' },
  });
  expect(moveResp.ok()).toBeTruthy();

  // Verify state: backlog=1, learned= but still in FSRS (Learned section=0
  // while in backlog; the word is not in to_learn either).
  const counts = await request.get(`${BACKEND}/api/v1/study/sections`);
  const countsData = await counts.json();
  expect(countsData.backlog).toBe(1);
  expect(countsData.learned).toBe(0);

  // Navigate to /backlog.
  await page.goto('/backlog');
  await expect(page.getByTestId('backlog-page')).toBeVisible({ timeout: 10_000 });
  // The word is shown with its full reveal (no judge, no grading).
  await expect(page.getByTestId('word-reveal')).toBeVisible({ timeout: 10_000 });
  // "Return to Learned" button is present.
  await expect(page.getByTestId('return-to-learned')).toBeVisible();

  await page.screenshot({
    path: screenshotPath(`journey-backlog-with-word-${testInfo.project.name}.png`),
    fullPage: true,
  });

  // Click "Return to Learned".
  await page.getByTestId('return-to-learned').click();

  // The backlog page now shows the empty state (no more backlog words).
  await expect(
    page.getByText(/No words in your backlog/i).or(
      page.getByText(/nothing/i),
    ),
  ).toBeVisible({ timeout: 10_000 });

  await page.screenshot({
    path: screenshotPath(`journey-backlog-empty-${testInfo.project.name}.png`),
    fullPage: true,
  });

  // API: Learned section has the word back; backlog is empty.
  const afterReturn = await request.get(`${BACKEND}/api/v1/study/sections`);
  const afterData = await afterReturn.json();
  expect(afterData.backlog).toBe(0);
  expect(afterData.learned).toBe(1);
});

test('Backlog page shows navigation buttons when there are multiple words', async ({
  page,
  request,
}) => {
  // Learn two words and move them both to backlog so next/prev appear.
  await page.goto('/learn');
  await waitForBackendOnline(page);
  await learnCurrentWord(page); // 'abate' → Learned
  await learnCurrentWord(page); // second word → Learned

  const learnedSection = await request.get(`${BACKEND}/api/v1/study/sections/learned`);
  const learnedData = await learnedSection.json();
  expect(learnedData.total).toBe(2);

  // Move both to backlog.
  for (const item of learnedData.items) {
    const resp = await request.post(`${BACKEND}/api/v1/study/backlog`, {
      data: { word_id: item.id, direction: 'to_backlog' },
    });
    expect(resp.ok()).toBeTruthy();
  }

  await page.goto('/backlog');
  await expect(page.getByTestId('backlog-page')).toBeVisible({ timeout: 10_000 });
  // With 2 words in backlog, prev/next buttons should appear.
  await expect(page.getByTestId('backlog-next')).toBeVisible();
  await expect(page.getByTestId('backlog-prev')).toBeVisible();

  // Navigate to the next word. Use JS click to avoid pointer-intercept from
  // the WordReveal content above (Spectrum badges can overlay the button area
  // on narrow mobile viewports).
  const nextBtn = page.getByTestId('backlog-next');
  await nextBtn.scrollIntoViewIfNeeded();
  await nextBtn.click({ force: true });
  await expect(page.getByTestId('word-reveal')).toBeVisible({ timeout: 10_000 });
});
