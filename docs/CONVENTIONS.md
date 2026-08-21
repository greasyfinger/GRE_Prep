# Developer conventions

Pinned tool versions and quality commands for the GRE Prep repository. These are
the versions the project is developed and validated against.

> **New to the backend?** Read [`docs/BACKEND_GUIDE.md`](BACKEND_GUIDE.md) first
> — it is the top-down walkthrough that maps the `backend/app/` tree to a mental
> model (who owns scheduling vs. grading vs. facts, the review lifecycle, and an
> ordered reading path). This file covers toolchain and quality gates only.

## Toolchain versions

| Tool | Version | Pin |
| --- | --- | --- |
| Python | 3.12.x | `.python-version`, `backend/pyproject.toml` (`requires-python`) |
| Node.js | 22+ (dev on 24) | `.nvmrc`, `frontend/package.json` (`engines`) |
| Docker Compose | v2 | `infra/docker-compose.yml` |

The system default `python3` may be older than 3.12. Create the backend virtual
environment with an explicit interpreter (this repo uses `uv`):

```bash
uv venv backend/.venv --python 3.12
uv pip install --python backend/.venv/bin/python -e "backend[dev]"
```

## Repository layout

```text
backend/     FastAPI application (app/), tests/, Alembic migrations, pyproject.toml
frontend/    Vite + React + TypeScript + Adobe React Spectrum
fixtures/    Small deterministic test data (committed)
sources/     Source adapters and schemas (no downloaded data)
tests/e2e/   Playwright browser tests
infra/       Docker and local orchestration
scripts/     Task control and validation scripts
docs/        Product, architecture, sources, validation, decisions
artifacts/   Ignored validation evidence (per task)
```

## Backend quality gates

Run from `backend/` (use the venv interpreter, e.g. `.venv/bin/<tool>`):

```bash
ruff check .        # lint + import sort
ruff format --check .
mypy app            # strict typing
pytest -q           # unit/integration tests
```

Configuration lives in `backend/pyproject.toml` (`[tool.ruff]`, `[tool.mypy]`,
`[tool.pytest.ini_options]`).

## Frontend quality gates

Run from `frontend/`:

```bash
npm run lint        # ESLint (flat config, 0 warnings)
npm run test -- --run   # Vitest
npm run build       # tsc project build + vite build
```

Configuration lives in `frontend/eslint.config.js`, `frontend/tsconfig*.json`,
`frontend/vite.config.ts`, `frontend/vitest.config.ts`.

## Conventions

- Line endings LF, UTF-8, final newline (`.editorconfig`).
- Python: 100-char lines, 4-space indent, Ruff-sorted imports, strict mypy.
- TypeScript/JSON/YAML/CSS: 2-space indent.
- Business rules live in services/pure functions, not route handlers or ORM models.
- All timestamps are UTC internally; user-facing calendar behavior uses the
  configured timezone.
- Never commit secrets, local databases, third-party datasets, model weights,
  build products, or `artifacts/` output (`.gitignore` enforces this).
