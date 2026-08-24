# GRE Vocabulary Tutor

A local-first adaptive GRE vocabulary tutor with a FastAPI backend, Adobe React Spectrum frontend, SQLite persistence, curated lexical sources, and an optional local MLX tutor.

## Getting started

The app and its data are loaded in **two separate steps** — starting the app
does NOT load any words, so a fresh install shows an empty catalog until you
load the data.

Run inside a **tmux session** so the app (and the local model server) keep
running after you disconnect:

```bash
tmux new -s gre        # start a persistent session (reattach later: tmux attach -t gre)

# 1) Start the app (builds images, runs migrations, waits until healthy).
make up
# On the first run this creates a .env from .env.example. Edit it only if you
# want the optional shared leaderboard, then run `make up` again.

# 2) Load the full catalog (~1,020 words) + etymology + relations.
make setup
# Loads the real datasets from ./data and enriches them (takes a few minutes).
# `make setup` also starts the app, so you can run it instead of `make up`.
```

Then open http://localhost:8080.

- Empty screen after `make up`? That's expected — run `make setup` to load the words.
- First `make setup` downloads the datasets into `./data/` automatically (vocab, etymology, relations) — just needs internet; the per-word etymology fetch makes the first run take a few minutes. Runs after that are cached.
- Data lives on the `gre_data` volume and survives `make down`. Use `make down-v` to wipe it (fresh start).

## Run locally with Docker

Production-like local composition (backend + nginx-served frontend, SQLite on a
named volume). Verified by `scripts/smoke-compose.sh`.

```bash
# Start (builds images, runs migrations, waits for health):
docker compose up -d --build

# Frontend:  http://localhost:8080
# API:       http://localhost:8080/api/v1/health  (proxied)
#            http://localhost:8000/api/v1/health  (direct)

# Stop and remove containers (SQLite data volume is preserved):
docker compose down

# Stop and also delete the SQLite data volume:
docker compose down -v
```

SQLite state lives on the `gre_data` volume and survives `docker compose down`
and service recreation. Run the full smoke test (build, health, proxy, and
persistence-across-recreation) with:

```bash
./scripts/smoke-compose.sh
```

### Judge-driven grading with the real local model

The learner types their understanding of a word; a local LLM **judge** grades it
against the curated definition and that grade drives FSRS scheduling (the learner
never self-scores). Point the containerized backend at a local MLX server:

```bash
# 1) Serve the model on the host (Metal). Use a port other than 8080 (the UI):
cd backend && source .venv/bin/activate
python -m mlx_lm server --model mlx-community/Qwen2.5-7B-Instruct-4bit --port 8090

# 2) Start the stack. The backend defaults to the host MLX server via
#    host.docker.internal:8090 (see docker-compose.yml):
make up && make seed
# open http://localhost:8080/learn, type an understanding, submit -> real grade.
```

**Swap the model with no code change** — everything is env-driven:

```bash
GRE_TUTOR_MODEL_NAME=mlx-community/Qwen2.5-14B-Instruct-4bit \
GRE_TUTOR_BASE_URL=http://host.docker.internal:8090/v1 \
  docker compose up -d --build
```

Leave `GRE_TUTOR_BASE_URL` empty to run fully offline: reviews are recorded
**ungraded** and the schedule is left unchanged (no self-scoring fallback).

## Run locally without Docker

Backend and frontend can also run directly; see `backend/README.md` and
`frontend/README.md`.

## Backup, export, and restore

Consistent SQLite backup (safe while the app is running), portable JSON export,
and a validated restore that atomically replaces the live database only after
checking the archive's schema revision, checksum, and integrity:

```bash
cd backend
.venv/bin/python -m app.cli backup ../backup.zip        # consistent snapshot + manifest + JSON export
.venv/bin/python -m app.cli restore ../backup.zip        # validated, atomic restore
.venv/bin/python -m app.cli restore ../backup.zip --validate-only
.venv/bin/python -m app.cli export ../export.json        # JSON dump only
```

A corrupt or schema-incompatible archive fails safely and leaves the live
database untouched.

## Testing

- Backend: `cd backend && .venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy app && .venv/bin/pytest -q`
- Frontend: `cd frontend && npm run lint && npm run test -- --run && npm run build`
- Contract drift: `./scripts/check-openapi.sh`
- Browser (Playwright, desktop + mobile): `npm --prefix tests/e2e run test`,
  `npm --prefix tests/e2e run test:a11y`, and
  `npm --prefix tests/e2e run test:responsive` (see `tests/e2e/README.md`).
- Security & privacy: `./scripts/security-check.sh`
- Offline core-study smoke: `./scripts/offline-smoke.sh`
- Everything, from a clean checkout: `./scripts/validate-all.sh`
  (set `SKIP_E2E=1` to skip the browser gates). A per-gate summary and all
  reports/screenshots are archived under `artifacts/P6-004/`.

## Known limitations

- Single local user only: no authentication, multi-user, or remote hosting
  (localhost is the security boundary; do not expose the service remotely
  without a dedicated hardening task).
- The MLX tutor is optional and off by default; when no `GRE_TUTOR_BASE_URL` is
  configured the tutor panel reports "unavailable" and the core study flow works
  unchanged. Tutor content is always labeled generated.
- Backup/restore is SQLite-only and replaces (never merges) the database.
- `pip-audit` is not a pinned dependency; `scripts/security-check.sh` runs it
  only if present and does not fail the gate on advisories unless
  `STRICT_AUDIT=1`.
- The bundled fixtures are a small deterministic sample, not the full catalog;
  the real catalog and enrichment snapshots are fetched locally and never
  committed.

## Start an agent run

```bash
cd /Users/narotamn/gitme/gre_prep
python3 scripts/taskctl.py ready
```

Select one ready task, then:

```bash
python3 scripts/taskctl.py start P0-001
# implement and validate
python3 scripts/taskctl.py note P0-001 "validation evidence"
python3 scripts/taskctl.py complete P0-001
```

See:

- `AGENTS.md` — mandatory agent protocol and invariants
- `docs/PRODUCT.md` — journeys and scope
- `docs/ARCHITECTURE.md` — system boundaries
- `docs/SOURCES.md` — vocabulary and enrichment provenance
- `docs/VALIDATION.md` — quality gates and Playwright strategy
- `tasks/backlog.yaml` — editable task graph
- `tasks/README.md` — task schema and commands

## Recommended long-running invocation

```bash
cd /Users/narotamn/gitme/gre_prep
hermes --yolo
```

Then instruct the agent to follow `AGENTS.md`, repeatedly select ready tasks, implement them, validate them, and stop on a genuine blocker or when the requested milestone is complete.
