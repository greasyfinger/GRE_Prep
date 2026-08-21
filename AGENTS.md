# GRE Prep Agent Harness

This repository is intended for autonomous, long-running implementation work. Read this file, `docs/PRODUCT.md`, `docs/ARCHITECTURE.md`, `docs/SOURCES.md`, `tasks/README.md`, and `tasks/backlog.yaml` before changing code.

## Product constraints

- Build a single-user, local-first GRE vocabulary tutor.
- Backend: Python 3.12+, FastAPI, SQLAlchemy, Alembic, SQLite.
- Frontend: React + TypeScript + Vite using Adobe React Spectrum components and tokens.
- Tutor: local MLX model (Qwen2.5-7B-Instruct-4bit for the current prototype; env-swappable with no code change), integrated through LangChain; use LangGraph only for the bounded tool loop. FakeJudge/FakeModel are for offline CI tests only — never the running prototype's grader.
- Factual enrichment: attributed Wiktionary/Kaikki etymology and Open English WordNet lexical relationships.
- Learners never self-score. An LLM judge grades the learner's typed understanding against the curated definition and produces the FSRS rating. The judge grade is persisted, attributable (model/prompt/schema/rubric versions), and human-overridable; the FSRS adapter still owns all scheduling math. The LLM never *silently* owns scheduling, pile membership, learner progress, or factual etymology.

## Working protocol

1. Run `python3 scripts/taskctl.py ready` and select one ready task with the highest priority.
2. Read the selected task, its dependencies, acceptance criteria, and validation commands.
3. Mark it in progress: `python3 scripts/taskctl.py start TASK-ID`.
4. Make the smallest coherent implementation that satisfies the task. Do not bundle unrelated cleanup.
5. Add or update automated tests for every behavior change.
6. Run the task's validation commands, then the relevant quality gates in `docs/VALIDATION.md`.
7. Store screenshots, traces, reports, or benchmark output under `artifacts/TASK-ID/` when required. Artifacts are ignored by Git.
8. Add a concise evidence note: `python3 scripts/taskctl.py note TASK-ID "what ran and what passed"`.
9. Adversarial verification before closing: run (or delegate to a subagent) a focused review that actively hunts for issues and inconsistencies in the just-completed work — fabricated/hopeful results, self-score leakage, schedule corruption on bad grades, fake-vs-real drift, doc/code mismatch, missing tests. Log every genuine finding as a NEW backlog task via `python3 scripts/taskctl.py add`. A task is closed only after real (never fabricated) command output confirms every acceptance criterion AND the adversarial pass is recorded in the note.
10. Mark complete only after every acceptance criterion is demonstrably satisfied and step 9 is done: `python3 scripts/taskctl.py complete TASK-ID`.
11. If blocked, use `python3 scripts/taskctl.py block TASK-ID "specific blocker"`. Do not fabricate results or mark partial work complete.

## Task modification rules

- `tasks/backlog.yaml` is the source of truth.
- New work must have a unique ID, workstream, dependencies, acceptance criteria, and validation commands.
- A task is ready only when all dependencies are complete.
- Prefer tasks that produce a working vertical slice over horizontal scaffolding.
- Split a task if it cannot be completed and verified in one focused agent run.
- Never rewrite completed task acceptance criteria to make existing work appear sufficient. Add a follow-up task instead.

## Invariants

- Piles are derived views: Not Done = new; Revision = learning/relearning or due; Done = introduced and not due.
- Review events are append-only and idempotent.
- Reimporting catalog data cannot erase learner state, notes, reviews, or generated content.
- Due work cannot silently disappear because of display limits.
- Time behavior is UTC internally and tested with a frozen clock; user-facing calendar behavior uses the configured timezone.
- The core study flow works when the tutor model and network are unavailable.
- Curated facts retain source, URL, license, revision/version, retrieval time, and content hash.
- Generated examples and mnemonics are labeled generated.
- Never commit downloaded third-party datasets, model weights, secrets, local databases, or test artifacts.

## Validation discipline

- Do not report success without real command output.
- Backend gates: Ruff, mypy, pytest.
- Frontend gates: ESLint, TypeScript build, Vitest.
- Contract gate: generated OpenAPI client/schema drift check.
- Browser gate: Playwright critical journeys with screenshots at desktop and mobile widths.
- Accessibility gate: axe checks and keyboard-only completion of the core study flow.
- Use deterministic local fixtures and fake LLM/tool responses in CI.
- Live-source and real-model checks are explicit opt-in validation tasks, never required by normal unit tests.

## Browser testing

Prefer repository Playwright tests because they are repeatable. A configured Playwright MCP may also be used for exploratory validation and screenshots, but any behavior relied on for completion must be encoded as a Playwright test or documented manual validation with an artifact path.

## Safety and scope

- Localhost is the initial security boundary. Do not expose the service remotely without a dedicated hardening task.
- Online tutor tools are allowlisted semantic tools, not arbitrary URL browsing.
- No shell, code execution, filesystem write, or progress mutation tools are exposed to the tutor model.
- Keep acquisition (`fetch`), normalization, validation, population, and enrichment as separate commands/adapters.
