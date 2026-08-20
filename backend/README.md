# GRE Prep backend

FastAPI application for the local-first GRE vocabulary tutor.

## Setup

The system `python3` may be older than 3.12. Create the venv with an explicit
3.12 interpreter (this repo uses [`uv`](https://github.com/astral-sh/uv)):

```bash
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -e ".[dev]"
```

## Run the server

One documented command (uses `GRE_HOST`/`GRE_PORT`, default `127.0.0.1:8000`):

```bash
.venv/bin/gre-backend serve
```

Or directly with uvicorn:

```bash
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Then:

- Health (liveness): <http://127.0.0.1:8000/api/v1/health>
- Readiness (DB reachable): <http://127.0.0.1:8000/api/v1/ready>
- Version: <http://127.0.0.1:8000/api/v1/version>
- OpenAPI: <http://127.0.0.1:8000/api/v1/openapi.json>
- Swagger UI: <http://127.0.0.1:8000/api/v1/docs>

## Configuration

Environment variables are prefixed `GRE_` (see `.env.example`). Invalid
configuration exits with code 2 and an actionable message.

## Quality gates

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy app
.venv/bin/pytest -q
```
