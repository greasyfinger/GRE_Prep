# GRE Vocabulary Tutor

A local-first adaptive GRE vocabulary tutor with a FastAPI backend, Adobe React Spectrum frontend, SQLite persistence, curated lexical sources, and an optional local MLX tutor.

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

## Run locally without Docker

Backend and frontend can also run directly; see `backend/README.md` and
`frontend/README.md`.

## Testing

- Backend: `cd backend && .venv/bin/ruff check . && .venv/bin/mypy app && .venv/bin/pytest -q`
- Frontend: `cd frontend && npm run lint && npm run test -- --run && npm run build`
- Contract drift: `./scripts/check-openapi.sh`
- Browser (Playwright, desktop + mobile): `npm --prefix tests/e2e run test` and
  `npm --prefix tests/e2e run test:a11y` (see `tests/e2e/README.md`).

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
