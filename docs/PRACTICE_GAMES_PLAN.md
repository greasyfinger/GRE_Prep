# Practice Games (Quiz + Matching) — implementation plan

Recycle the learner's **learned** words (introduced AND NOT in backlog) into two
deterministic games — a multiple-choice **Quiz** and a **Matching** game — built
purely from stored catalog data (word, definition, synonyms). No LLM/tutor
involvement; all logic is deterministic and unit-testable with fixtures.

Checkpoint before starting: commit the current leaderboard/review work first so
this lands on a clean base.

## Product

New **Practice** section (nav item + `/practice` route) next to Learn. Flow:
1. Setup screen: pick a game (Quiz or Matching), a **type** filter, and a
   **groups** filter, then start.
2. Play screen for the chosen game.

### Filters (both games)
- **Type**: `definition` (word ↔ meaning) | `synonym` (word ↔ synonym) | `both`
  (each item randomly one or the other).
- **Groups**: multi-select of catalog group numbers. Only groups that actually
  have eligible learned words are shown; a group is eligible for a given type
  only if it has learned words satisfying that type (synonym mode needs ≥1
  synonym on the word). Empty selection = all eligible groups.

### Pool
Always the learner's **learned** words: introduced (`state != new`) AND
`in_backlog == False`. Synonyms come from `Definition.synonyms` (JSON list,
sourced from the vocabmountain catalog — ~99% coverage); meaning comes from
`Definition.definition`. Do NOT use OEWN relations for games.

## Data facts (verified)
- `Word.group_number` exists and is indexed.
- `Definition.definition` (text) and `Definition.synonyms` (nullable JSON-encoded
  list) per sense.
- Learned pool query already exists: `app/learning/piles.py::_learned_query()`.
- ~1019/1020 catalog words have ≥1 synonym; 1 has none (eligibility filter
  handles it).

## Backend — new package `app/games/`

All read-only. Never touch scheduler state / reviews / attempts (same invariant
as the leaderboard path). Deterministic given a seed (accept an optional `seed`
query param so tests are stable; default to a random seed in the endpoint).

### `app/games/service.py`
`GameService(session, clock)` with:

- `eligible_options(*, type_) -> GameOptions`
  Returns, per group that has ≥1 eligible learned word for `type_`:
  `{group_number, definition_count, synonym_count, eligible_count}`. Used to
  populate the group selector and to disable a type with zero eligible words.

- `build_quiz(*, type_, groups, count, seed) -> QuizRound`
  - Pool = learned words in `groups` (or all eligible if empty) that satisfy
    `type_` (has a definition; and for synonym/both, has ≥1 synonym for the
    synonym variant).
  - For each of up to `count` questions: pick a word, choose the prompt/answer
    per `type_` (`both` => randomly definition or synonym for that question),
    and draw **3 distractors** from OTHER learned words' answers of the same
    kind (unique, never equal to the correct answer). Distractors are other
    words' meanings/synonyms — plausible and same-kind.
  - Each question: `{word, slug, kind: "definition"|"synonym", prompt, options[4]
    (shuffled), answer_index, group_number}`.
  - Guard: need ≥4 eligible words (1 correct + 3 distractors). If fewer, return
    `QuizRound(questions=[], not_enough=True, needed=4, available=n)`.

- `build_matching(*, type_, groups, size, seed) -> MatchingRound`
  - `size` pairs (default 5, clamp e.g. 3..8). Each pair `{word, slug, kind,
    match_text, group_number}` where `match_text` is the meaning or a synonym.
  - Guard: need ≥2 eligible words; else `MatchingRound(pairs=[], not_enough=True,
    needed=2, available=n)`.

Determinism: use `random.Random(seed)` locally; never the global RNG.

### `app/api/v1/games.py`  (prefix `/study/games`, register in router.py)
- `GET /study/games/options?type=definition|synonym|both`
  -> `GameOptionsOut { groups: [{group_number, definition_count, synonym_count,
  eligible_count}], total_eligible }`.
- `GET /study/games/quiz?type=&groups=1,3&count=10&seed=`
  -> `QuizRoundOut { questions: [...], not_enough, needed, available }`.
- `GET /study/games/matching?type=&groups=&size=5&seed=`
  -> `MatchingRoundOut { pairs: [...], not_enough, needed, available }`.
- `groups` parsed as comma-separated ints; empty/omitted = all eligible.
- Validate `type` against the enum; 422 via ProblemException on bad input.

### Schemas (`app/api/v1/schemas.py`)
`GameType` (str enum), `GameGroupOption`, `GameOptionsOut`, `QuizQuestionOut`,
`QuizRoundOut`, `MatchingPairOut`, `MatchingRoundOut`. Answer text is included
(client grades locally); no secrets.

### Backend tests (`tests/games/`)
- Options: only groups with eligible learned words appear; synonym-type excludes
  the no-synonym word; counts correct.
- Quiz: 4 unique options; exactly one correct at `answer_index`; distractors are
  other words' same-kind answers; `both` yields a mix over a fixed seed; group
  filter respected; `not_enough` when <4.
- Matching: `size` pairs, unique words, `match_text` correct per kind;
  `not_enough` when <2.
- Determinism: same seed => same round; read-only (no rows written: assert
  review/attempt/scheduler counts unchanged).
- API: each endpoint 200 + shape; bad `type` => 422; `groups` parsing.

Gate: `ruff check . && mypy app && pytest -q`.

## Frontend — `src/features/practice/`

Reuse the generated types (regenerate after backend lands). Add:
- `src/api/games.ts`: `fetchGameOptions(type)`, `fetchQuiz(params)`,
  `fetchMatching(params)` via the existing api client + generated schema types.
- Route `/practice` in `App.tsx`; nav item "Practice" in `AppShell.tsx`
  NAV_ITEMS **right after Learn**. (Watch the 390px mobile nav overflow — there
  are e2e responsive tests asserting <=2px; a 6th item may need the existing
  wrap/gap handling — verify.)
- `PracticePage.tsx`: setup — game toggle (Quiz/Matching), type
  (Definition/Synonym/Both), group multi-select. Group options come from
  `GET /study/games/options?type=…`; refetch options when type changes; only
  eligible groups shown; disable a type/Start when `total_eligible` too low,
  with a clear "learn more words first" empty state.
- `QuizGame.tsx`: render question prompt + 4 option buttons; on pick reveal
  correct/incorrect (compare to `answer_index`), tally score, Next; end summary
  + Play again.
- `MatchingGame.tsx`: two columns (words | meanings-or-synonyms), tap one then
  the other to pair; correct pair locks/greens, wrong flashes; finish when all
  paired; Play again.
- Spectrum tokens only; dark-mode safe; testids: `practice-page`,
  `game-quiz`, `game-matching`, `type-definition|synonym|both`,
  `group-option-{n}`, `start-game`, `quiz-question`, `quiz-option`,
  `quiz-result`, `quiz-score`, `match-word-{n}`, `match-meaning-{n}`,
  `match-result`, `practice-empty`.
- Unit tests (vitest) for each component with mocked fetch: setup filters,
  quiz correct/incorrect, matching pair success/fail, not-enough empty state.

Gate: `npm run lint && npm run build && npm run test -- --run`; then e2e
responsive + a11y to confirm the 6th nav item didn't reintroduce overflow.

## Contract + integration
- Regenerate OpenAPI + TS types (`python -m app.openapi_export`, `npm run gen:api`);
  drift check in sync.
- Rebuild Docker images; verify live: options/quiz/matching via API on the
  seeded/learned data, and a click-through of both games.

## Workstreams (subagents)
- **W1 (backend)**: `app/games/` service + schemas + `/study/games/*` endpoints
  + tests. Do NOT git commit. Gate: ruff/mypy/pytest. (No dependency; start now.)
- **W2 (frontend games UI)**: depends on W1's endpoints + regenerated types.
  PracticePage + QuizGame + MatchingGame + api/games.ts + route + nav + tests.
- **W3 (nav/route wiring + e2e)**: can be folded into W2; verify mobile nav
  overflow and add/adjust e2e practice specs.

Parent (me) regenerates the contract between W1 and W2, verifies every gate
independently, rebuilds Docker, checkpoints per wave, and runs the adversarial
pass (AGENTS.md step 9) before closing.

## Invariants / guardrails
- Games are read-only; assert no learner-state writes in tests.
- Deterministic (seeded RNG); no global random.
- Only learned words; respect group + type filters exactly.
- Never show a type/group with zero eligible words as playable.
- Distractors must be plausible (same kind) and never duplicate the answer.
