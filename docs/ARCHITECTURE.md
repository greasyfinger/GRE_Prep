# Architecture

## Repository shape

```text
backend/                 FastAPI application and Python tests
frontend/                React, TypeScript, React Spectrum, Vitest
scripts/                 task and data acquisition utilities
sources/                 source adapters and schemas (no downloaded data)
tests/e2e/               Playwright browser tests
fixtures/                small deterministic test data
artifacts/                ignored validation evidence
infra/                    Docker and local orchestration
```

## Backend modules

- `config`: typed environment configuration.
- `db`: SQLAlchemy engine/session and Alembic migrations.
- `catalog`: sources, imports, words, definitions, examples, lexical relations.
- `learning`: learner settings, FSRS state, derived piles, queue selection, judge-driven review submission + append-only understanding attempts.
- `reviews`: sessions, idempotent submissions, append-only events.
- `enrichment`: fetch/normalize/validate/cache adapters with provenance.
- `tutor`: context builder, shared LangChain seam (`llm.py`), the judge/evaluator (`judge_service.py`) + reactive tutor (`remediation_service.py`), bounded LangGraph tool loop for the optional generation actions, structured responses, cache.
- `analytics`: progress, confidence, retention, schedule drift, streaks.
- `api`: versioned HTTP routers and error contracts.

Business rules live in services/pure domain functions, not route handlers or ORM models.

## Frontend modules

- Application shell and routing.
- Typed API client generated or checked against OpenAPI.
- Dashboard.
- Learn session.
- Review session.
- Word detail and tutor panel.
- Progress and study-plan settings.
- Shared React Spectrum composition and application state/query cache.

## Data ownership

### Curated/imported

Sources, snapshots, vocabulary, definitions, examples, etymologies, pronunciation, relations, and full provenance.

### Learner

Settings, scheduler state, review events, study sessions, notes, understanding attempts (append-only, with the judge grade + any human override), and plan. Imports cannot delete or overwrite this domain.

### Generated

Tutor and judge output with content type, model/revision, quantization, prompt version, source hashes, citations, generation time, and approval status.

## Scheduling

Use a maintained Python FSRS implementation behind a local adapter. Persist the algorithm state and version. The FSRS rating is **not** self-chosen: the learner types their understanding, an LLM judge grades it against the curated definition, and that grade (or a human override) is the rating the adapter consumes. The adapter still owns all scheduling math; the judge only supplies the rating input. When the judge is unavailable the attempt is recorded ungraded and the schedule is left unchanged. Queue ordering:

1. Due learning/relearning.
2. Overdue review by risk/lateness.
3. Review due today.
4. New cards up to daily limit.

All timestamps are UTC. A configurable clock is injected into scheduling and schedule analytics.

## Tutor graph

```text
build_context -> call_model -> final?
                         | no
                         v
                authorize_tool -> execute_tool -> sanitize
                         |______________________________|
```

At most two tool calls. Pydantic validates tool arguments and final output. Tools are semantic (`lookup_etymology`, `lookup_lexical_relations`), implementation-controlled, and allowlisted. No arbitrary URL, shell, code, or progress-write capability.

All model interaction goes through one shared LangChain seam, `app/tutor/llm.py` (`LlmClient` protocol + `ChatModelClient` over `langchain_openai.ChatOpenAI`). It exposes exactly two capabilities: `structured(messages, schema)` for single-shot parsed output (used by the judge and reactive tutor) and `generate_with_tools(messages, tools)` for one bounded-loop turn. LangChain owns messages, `with_structured_output` parsing, and `bind_tools`; there is no bespoke JSON scraping. The seam returns `None` when no model URL is configured, which is the graceful-degradation signal that keeps the core study flow working.

Start model evaluation with an available Qwen-family 7B–9B instruct MLX model at 4-bit and a 16K operational context. The exact model and quantization are pinned only after the benchmark task passes quality and latency thresholds.

## Leaderboard (opt-in)

An optional shared scoreboard, deliberately decoupled from the study core:

- **Separate service, own DB.** The ranked leaderboard page and its data live in a standalone app (its own repo, deployed independently). This app never renders the table; it only pushes a snapshot and links out. Configured by `GRE_LEADERBOARD_URL` (backend) / `VITE_LEADERBOARD_URL` (frontend build). Empty URL disables the feature everywhere.
- **Derived snapshot, never a writer.** `app/leaderboard/service.py` builds the payload purely from `MetricsService.report()` (`learned_words` = sum of per-group Done). The sync path reads only; it never touches scheduler state, reviews, or attempts. `POST /api/v1/leaderboard/sync` is fire-and-safe: it swallows network/timeout/HTTP errors and returns `{ok, name_taken, detail}`, so a down leaderboard cannot break studying.
- **Identity = username + secret token.** The display name (`leaderboard_username`) is editable learner data on `LearnerSettings`, surfaced through the plan-settings GET/PUT. The owner token (`leaderboard_token`) is a `secrets.token_urlsafe(32)` generated once and stored beside it; it proves name ownership to the remote service (which rejects a taken name with 409 → surfaced as `name_taken`). The token is a secret: never returned by any API, never shown in the UI, never logged.

## Local deployment

Initial local composition:

- `frontend` development/build service.
- `backend` FastAPI service.
- SQLite file on a mounted local volume.
- Optional separate MLX OpenAI-compatible server on the host, configured by URL.

Production-like local mode serves the built frontend through a small web server or FastAPI static mount. Exact choice is a reversible implementation task.

## API conventions

- `/api/v1` version prefix.
- Problem-details-style structured errors.
- Idempotency key required for review submissions.
- Pagination for catalog/history lists.
- OpenAPI is treated as a tested contract.
- Health, readiness, and version endpoints.

## Key risks

- Scheduler correctness: isolate adapter; frozen-clock and invariant tests.
- Import replacement: source-neutral normalized schema and immutable import snapshots.
- Licensing: source-attributed records and bundled notices.
- Small-model tool reliability: structured schemas, bounded graph, benchmark before pinning.
- UI drift: Spectrum tokens, Playwright screenshots, accessibility gate.
- Long-running scope drift: dependency-aware tasks with explicit acceptance and evidence.
