# Quickstart — run & test the GRE tutor locally

The learner types what they think a word means; a local LLM **judge** grades that
understanding against the curated definition, and the grade drives the FSRS
schedule. The learner never self-scores. This guide is the copy-paste path to run
and test it on your Mac.

Prereqs: Docker Desktop running, Python venv at `backend/.venv`, `npm ci` done in
`frontend/` and `tests/e2e/`. Everything runs on localhost.

---

## A. Run the full prototype with the real model (what to demo)

```bash
cd /Users/narotamn/gitme/gre_prep
make up          # starts the model on the host + builds/starts the containers
make seed        # imports the 8-word deterministic fixture (first run only)
```

`make up` starts the MLX judge model on the host automatically (it can't run
inside the Linux container — no GPU passthrough), waits for it, then brings the
containers up wired to it. Then open **http://localhost:8080/learn**, type an
understanding, hit **Submit** → real Qwen-7B grade + correction, word scheduled.

Run WITHOUT the model (offline): `make up OFFLINE=1` — reviews are recorded
**ungraded** and the schedule is untouched (never a self-score).

Swap the model with no code change:

```bash
GRE_TUTOR_MODEL_NAME=mlx-community/Qwen2.5-14B-Instruct-4bit make up
```

Shut down (stops the containers AND the model):

```bash
make down        # KEEP the SQLite data volume
make down-v      # also wipe the data volume (fresh next time)
```

Useful: `make ps`, `make logs`, `make health`, `make open`, `make model-status`.

---

## B. Run the automated tests (no model needed — deterministic)

```bash
# Backend: ruff + mypy + pytest  (287 tests)
cd backend && source .venv/bin/activate
ruff check app tests && ruff format --check . && mypy app && pytest -q

# Frontend: eslint + tsc build + vitest  (65 tests)
cd ../frontend
npm run lint && npm run build && npm run test -- --run

# Browser end-to-end (Playwright, desktop+mobile, uses a deterministic
# fake judge — starts its own backend+frontend automatically):
cd ../tests/e2e && npx playwright test

# Everything, one command, from the repo root:
cd /Users/narotamn/gitme/gre_prep && ./scripts/validate-all.sh
#   -> prints a per-gate PASS/FAIL summary; expect "OVERALL: PASS".
#   SKIP_E2E=1 ./scripts/validate-all.sh   # skip browser gates
```

---

## C. Prove the REAL model grades (API-level smoke)

```bash
# Serve the model (terminal 1, as in A), then:
cd /Users/narotamn/gitme/gre_prep && ./scripts/judge-smoke.sh
#   grades a correct vs. a wrong understanding of a seeded word and asserts the
#   correct one scores no worse than the wrong one. Fails cleanly if no model.
```

---

## Where things live

- Judge (grades understanding):        `backend/app/tutor/judge_service.py`
- Reactive tutor (explains the gap):   `backend/app/tutor/remediation_service.py`
- Shared LangChain seam over the model: `backend/app/tutor/llm.py`
- Review flow (judge grade -> FSRS):   `backend/app/learning/service.py`
- Scheduler (the only due-date math):  `backend/app/learning/scheduler.py`
- Blind-recall UI:                     `frontend/src/features/learn`, `.../review`
- Full backend walkthrough for a new engineer: `docs/BACKEND_GUIDE.md`

## Model config (env, no code change)

- `GRE_TUTOR_BASE_URL`  — OpenAI-compatible endpoint; empty ⇒ offline/ungraded.
  In Docker the backend defaults to `http://host.docker.internal:8090/v1`.
- `GRE_TUTOR_MODEL_NAME` — e.g. `mlx-community/Qwen2.5-7B-Instruct-4bit`.
