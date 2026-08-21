# Validation strategy

## Required layers

### Backend

- Unit: normalization, queue ordering, scheduling adapter, confidence, calendar arithmetic, context construction.
- Property/invariant: reimport preserves learner data; due items remain represented; duplicate review submission is idempotent; incorrect review enters relearning.
- Migration: empty database and upgrade from each supported schema fixture.
- Contract: source fixture schema and normalized output; OpenAPI snapshots.
- Integration: full learn/review API workflows with temporary SQLite and frozen time.

### Frontend

- Component tests for all loading/empty/error/offline/model-unavailable states.
- Interaction tests for keyboard operation and rating controls.
- TypeScript and lint gates.

### Browser/Playwright

Critical journeys:

1. Fresh database and initial dashboard.
2. Learn a new word by typing an understanding the judge grades (no self-score control present).
3. Due review: a correct understanding is graded and the schedule advances.
4. Due review: a wrong understanding is graded `again` and the word relearns.
5. State persists after application restart/reload.
6. Judge/tutor unavailable without blocking study (attempt recorded ungraded).
7. Source attribution visible for etymology.
8. Study plan ahead/behind state.

Run at desktop (1440x900) and mobile (390x844). Capture stable screenshots at named checkpoints under `artifacts/<task>/playwright/`. Disable animations and freeze clock/data. Use role/label locators, never fragile CSS hierarchy selectors.

Add `@axe-core/playwright` checks for every primary page. The core learn/review flow must also be manually or automatically keyboard-completable.

A Playwright MCP may be used for exploratory inspection and screenshots. Repeatable completion evidence must be encoded in repository Playwright tests whenever practical.

### LLM and tools

- Fixed tutor evaluation set covering explanation, examples, confusables, etymology lookup, refusal to invent facts, fake quotations, and schema compliance.
- Fake model and fake online tools in CI.
- Graph paths: no tool, successful tool, missing source, timeout, malformed call, prompt injection in source text, and step limit.
- Real MLX benchmark records model revision, quantization, prompt version, structured-output success, factual score, tool-selection accuracy, latency, throughput, and peak memory.

### Operational

- Container health/readiness.
- Restart persistence.
- Backup/export and restore checksum/content checks.
- Offline core-study smoke test.
- Dependency/security audit.
- No secrets or third-party raw datasets in Git.

## Evidence convention

Each task may write ignored evidence to:

```text
artifacts/<TASK-ID>/
  commands.txt
  test-results/
  playwright/
  traces/
  coverage/
  benchmarks/
```

A task note in `tasks/state.json` summarizes exact commands and results. Do not store fabricated or hand-written “passing” output.

## Milestone gates

### Foundation

Clean checkout installs, migrates, starts, imports fixture, and passes health checks.

### Core vertical slice

Backend/API/UI tests prove all pile transitions, idempotency, review history, controlled time, and persistence.

### Tutor

Core remains usable without MLX/network; benchmark selects a pinned model; source/tool safety tests pass.

### Full MVP

All static checks and test suites pass; Playwright critical journeys pass at both viewports; axe has no serious/critical violations; backup restore succeeds; documentation matches actual commands.
