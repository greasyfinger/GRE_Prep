# Learn / Learned / Backlog restructure — implementation plan

Checkpoint before this work: commit 887c4e7 (clean revert point).

## Target model (authoritative)

A word is always in exactly ONE section:

- **To Learn** (undiscovered): never introduced. Handled by the **Learn** flow.
- **Learned** (in the review cycle): introduced, on the FSRS schedule, NOT in
  backlog. Handled by the **Review** flow (judge grades typed understanding).
- **Backlog** (needs relearning): introduced but MANUALLY moved out of Learned.
  Handled by a **Backlog** flow (Learn-like re-study, NO judge).

Key rules (from the user, verbatim intent):
1. No word ever leaves the review schedule once introduced. Backlog is an
   ADDITIONAL stored marker on top of the FSRS state, not a removal from it.
2. Backlog is entered ONLY by a manual move (never automatically on lapse).
3. Learn is reveal-first: a "Show" button reveals definition/etymology/relations.
   An OPTIONAL guess step exists to check the learner's intuition — the judge
   says "close / not close" but this NEVER grades or schedules anything.
4. In Learn you advance to the next NEW word only after the current word is
   moved to Learned ("Mark as learned" → creates the first FSRS schedule).
5. The judge is used for GRADING only in Review. In Learn it is only an
   optional non-grading intuition check.
6. Review keeps: judge grades typed understanding; skip/no-answer → worst
   possible score; and the learner may move the word to Backlog instead.
7. Learn has a tutor agent (chat/help) grounded in the word's curated
   definition/etymology/relations. Reuse the existing tutor seam
   (POST /tutor/{slug}; TutorPanel.tsx; actions explain/etymology/examples/
   compare/mnemonic/quiz).

## Current-state facts (already verified in repo)

- Piles today: `not_done | revision | done`, derived purely from FSRS state in
  backend/app/learning/piles.py (Pile enum + PileService). AGENTS.md invariant:
  "piles are derived views, never independently stored" — Backlog is the ONE
  exception (a stored flag), so document it as an intentional, minimal
  deviation for a manual-only marker.
- SchedulerState (backend/app/learning/models.py): has state/due/reps/lapses/
  card_json/introduced_at. Add `in_backlog: bool` here.
- StudyService (backend/app/learning/service.py): already has submit_review
  (judge), skip_review, manual_move(promote/demote), _require_introduced_state,
  MODE_* markers, append-only ReviewEvent + UnderstandingAttempt. Reuse these.
- Queue (backend/app/learning/queue.py): builds due learning/relearning/review
  + new. Backlog words must be EXCLUDED from the review queue.
- API study routes (backend/app/api/v1/study.py): /queue, /reviews, /skip,
  /moves, /reveal/{slug}, /sessions, /attempts/{id}.
- Catalog piles routes (backend/app/api/v1/catalog.py): GET /catalog/piles
  (counts) and /catalog/piles/{pile} (list). Pile enum drives these.
- Tutor: backend/app/api/v1/tutor.py + app/tutor/service.py + schemas.py
  (TutorAction enum). Frontend TutorPanel.tsx.
- Frontend sections: features/learn/LearnPage.tsx, review/ReviewPage.tsx,
  piles/PilePage.tsx, words/WordDetailPage.tsx, study/MoveButton.tsx.
  Routing + nav in app/App.tsx and app/AppShell*.
- OpenAPI is a tested contract: regenerate with
  `cd backend && python -m app.openapi_export` then
  `cd frontend && npm run gen:api`; drift gate: ./scripts/check-openapi.sh.
- Gates: backend ruff+mypy+pytest; frontend eslint+tsc+vitest; e2e Playwright.
  One-shot: ./scripts/validate-all.sh (SKIP_E2E=1 to skip browser).
- Backend venv: backend/.venv (python 3.12). Host python3 is 3.9 — use the venv
  for backend work.

## Naming decision

Keep the internal `Pile` enum values but re-map to the user's model to minimize
churn AND stay honest:
- Section "To Learn"  == existing `not_done` (never introduced).
- Section "Learned"   == introduced AND NOT in_backlog (this is the review cycle;
  union of today's due+not-due review/learning/relearning states).
- Section "Backlog"   == introduced AND in_backlog == True.
Rename is a judgment call; prefer ADDING a `backlog` concept and a
`learned` view rather than deleting `revision`/`done`, to avoid breaking
analytics that read pile counts. Coordinate the exact enum in Workstream A and
propagate; do not let A and later work diverge on names.

## Workstreams (dispatch order matters — A is the foundation)

### A. Backend foundation: backlog state + section model  [do FIRST]
- Add `in_backlog: bool` (default False, not null) to SchedulerState + Alembic
  migration 0008 (upgrade adds column w/ server_default false; downgrade drops).
- Extend PileService / add section views: to_learn, learned, backlog. Backlog =
  introduced & in_backlog; learned = introduced & not in_backlog; to_learn =
  not introduced. Counts must remain exact and independent of display limits.
- Exclude in_backlog words from the review queue (queue.py) so Review never
  surfaces a backlogged word.
- StudyService: add `move_to_backlog(word_id)` and `return_to_learned(word_id)`
  — manual only, set/clear the flag, append an audit ReviewEvent-style record OR
  a lightweight log (do NOT fabricate an FSRS rating; the flag move is not a
  recall event — this differs from promote/demote which DO rate). Keep FSRS
  state intact. Guard: only introduced words can be moved to backlog.
- Unit tests: flag set/clear, section membership, queue exclusion, guard.
- Run: cd backend && .venv/bin/ruff check . && .venv/bin/mypy app &&
  .venv/bin/pytest -q  (all pass). Verify migration up/down/up.

### B. Backend: Learn intuition-check (non-grading) + API   [after A]
- New endpoint POST /study/intuition (or /study/learn-check): input word_id +
  learner's guess text; calls the judge to compare guess vs definition and
  returns a NON-GRADING verdict ("close"/"not close" + short note). MUST NOT
  create/modify SchedulerState, ReviewEvent, or any grade. Works with judge
  offline by returning available=false (never blocks Learn).
- "Mark as learned" from Learn: introduce the word (create first FSRS schedule)
  WITHOUT a judge grade — use a neutral first rating (decide: Good is the
  natural "I've studied it" default; document the choice). This is what moves a
  word from To Learn → Learned.
- API + schemas + OpenAPI regen. Tests.

### C. Backend: move endpoints + queue/section API           [after A]
- POST /study/backlog {word_id, direction: to_backlog|to_learned}.
- Section list/count endpoints: reuse /catalog/piles with the new sections, or
  add /study/sections. Keep the contract clean; regenerate OpenAPI.
- Tests + gates.

(B and C can run in parallel once A lands; both depend on A's enum/flag names.)

### D. Frontend: Learn reveal-first + tutor                  [after B]
- LearnPage: show the word; a "Show" button reveals WordReveal (definition,
  etymology, relations). Optional intuition input → calls /study/intuition →
  shows "close/not close" note (clearly NOT a grade). "Mark as learned" button
  → calls the introduce/mark-learned endpoint → advances to next new word.
- Embed TutorPanel (existing) in Learn for chat/help grounded in the word.
- Vitest tests (mock fetch): reveal, intuition check, mark-learned advances.

### E. Frontend: Backlog section + Review updates            [after C]
- New Backlog route + nav item (App.tsx, AppShell). Backlog page = Learn-like
  re-study for in_backlog words, NO judge, NO grading; a "Return to learned"
  button (calls /study/backlog to_learned).
- Review: keep judge grading + skip→worst-score; replace/augment the demote
  action with "Move to backlog" (calls /study/backlog to_backlog). Ensure a
  backlogged word disappears from the Review queue.
- Update PilePage / labels to the To Learn / Learned / Backlog names.
- Vitest tests for each behavior.

### F. Integration: contract + gates + e2e + manual render    [LAST, single agent]
- Regenerate OpenAPI, run ./scripts/check-openapi.sh (no drift).
- Full gates: backend ruff+mypy+pytest, frontend eslint+tsc+vitest.
- Update/extend Playwright e2e (tests/e2e/specs) for the new journeys:
  Learn reveal → mark learned → appears in Learned/Review; Review skip → worst
  score; move to Backlog → appears in Backlog, gone from Review; return to
  learned. Desktop + mobile screenshots.
- VERIFY IT RENDERS: with the stack running (make up), hit the pages and
  confirm the new Learn/Backlog UI actually shows (not just green tests).
- Update QUICKSTART/PRODUCT docs to describe the three sections.

## Validation gates every workstream must pass before "done"
- Backend: `cd backend && .venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy app && .venv/bin/pytest -q`
- Frontend: `cd frontend && npm run lint && npm run build && npm run test -- --run`
- Contract: `./scripts/check-openapi.sh`
- Never report success without real command output. Do not fabricate.
- Add/adjust tests for every behavior change (AGENTS.md).
- Do NOT commit (leave commits to the human); report a summary + exact files.
