# Leaderboard Integration Implementation Plan

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task.

> **CONTRACT SOURCE OF TRUTH:** The leaderboard API this repo posts to is already built and working in the separate repo `/Users/narotamn/gitme/gre_leaderboard`. Treat its `README.md` and `app/schemas.py` as the authoritative contract — the backend sync payload (Part B) must match the `POST /scores` body field-for-field: `username, token, learned_words, introduced_words, total_reviews, overall_accuracy, retention_estimate?, streak_days?`. Do NOT re-create the leaderboard app in this repo.
>
> **Identity/anti-spoof model (READ THIS):** The leaderboard is guarded by a per-learner secret **token**, not by username. The token is the true owner key; the username is a display name the token owns. On `POST /scores`: unknown name → claim; name owned by this token → update; name free but token already owns another name → rename (score moves, no orphan); name owned by a DIFFERENT token → **HTTP 409** "username already taken". This repo must (a) generate the token once and persist it, (b) send it on every sync, (c) surface a 409 to the user as "that name's taken, pick another." The token is a secret: never log it, never show it in the UI, never return it from any endpoint.

**Goal:** Add an opt-in shared leaderboard: each user runs the GRE tutor locally, syncs a score snapshot to a small separately-deployed app, and views the ranked standings on that app's own web page (linked from the tutor's Progress page). This repo does NOT render the leaderboard table — it only pushes scores and links out.

**Architecture:** Three loosely-coupled pieces. (1) A SEPARATE, already-built standalone app living in its OWN repo `gre_leaderboard` (parallel to this one, NOT a subfolder here) — it owns the leaderboard web page (plain HTML served at `/`) plus the `POST /scores` upsert and `GET /leaderboard` API, backed by its own SQLite file, deployed once to Render.com free tier. **This repo does not contain, build, or render the leaderboard table.** (2) This repo's backend exposes a `POST /api/v1/leaderboard/sync` endpoint that reads current metrics and forwards a snapshot to the remote service. (3) This repo's frontend adds a "Sync my score" button + a "View leaderboard" link (to the deployed app's URL) on the Progress page — no table rendering here. The main app treats the leaderboard as fully optional — if `GRE_LEADERBOARD_URL` is empty, the sync endpoint is a no-op and the frontend hides the section.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, SQLite, httpx (backend HTTP client); React + TypeScript + React Spectrum, TanStack Query (frontend); Docker + Render.com (deploy).

**Key design decisions (rationale so the implementer doesn't second-guess):**
- **Sync is explicit, not on every review.** Pushing on the review hot path couples the leaderboard to the core study flow and violates "the core study flow works when tutor/network are unavailable." Instead the frontend calls a dedicated sync endpoint. A later enhancement can auto-sync after a session ends, but keep it decoupled.
- **No auth.** Per the user: pick a username, last write wins. Username collision is acceptable and out of scope. This is explicitly a friends-only, low-stakes feature. Do NOT add tokens/login — that was considered and rejected.
- **The leaderboard service never touches learner state and lives in its own DB.** Preserves the repo invariant that imports/enrichment/leaderboard cannot corrupt learner progress.
- **Snapshot is derived, not authored.** All numbers come from the existing `MetricsService.report()`. The leaderboard is a read-only projection, consistent with analytics being derived views.
- **Ranking metric = learned (mastered) words, not merely introduced.** A word counts toward the leaderboard only when it is in the "Done" pile: introduced AND not currently due (the learner is retaining it). This is the `done` count already computed per group in `MetricsService._group_completion`. `introduced_words` is still sent as a secondary/context field, but rank is on `learned_words`. Rationale: a "leaderboard" should reward genuine mastery, matching the user's insistence that progress reflect real recall, not activity.
- **Caveat — "learned" is point-in-time.** The `done` count reflects words not *currently* due, so it dips when reviews come due and recovers after they're answered. This is honest (it mirrors the Done pile the user already sees) but means a synced score is a snapshot of "retained right now," not a monotonic all-time high. Documented for users; do NOT try to fake a monotonic counter, which would misrepresent retention.

---

## Assumptions & open questions

- `GRE_USERNAME` identifies this user on the leaderboard. Empty username => sync is refused with a clear message (nothing to attribute).
- `streak_days` is not currently a single field on `MetricsReport`. Confirm during Task 3 whether to derive it from `daily_activity` (consecutive days ending today with `reviews > 0`) or drop it from v1. Plan derives it; if that proves fiddly, ship without it.
- Render.com free web services **spin down when idle** and cold-start on next request (~30–60s). Acceptable for this use case. Note it in the leaderboard README.
- httpx is the chosen client; confirm it's already a backend dependency in Task 2 (it usually ships transitively via FastAPI/starlette test stack, but add it explicitly to `pyproject.toml` if missing).

---

## Part A — Standalone leaderboard app — ✅ DONE (separate repo `gre_leaderboard`)

**This part is NOT in this repo and is already built.** It lives in its own repo
at `/Users/narotamn/gitme/gre_leaderboard` (parallel to `gre_prep`). Do not
re-create it here. This section documents the CONTRACT the integration below
depends on, and the deploy step that still needs a human.

**What it is:** a tiny standalone FastAPI app that OWNS the leaderboard web page
and its data. It knows nothing about GRE/FSRS. Built, tested (ruff + mypy + 12
pytest passing), and smoke-tested live.

**Contract this repo depends on:**
- `GET /` — the leaderboard **web page** (plain HTML, auto-refreshing table).
  This is what users open in a browser. This repo links to it; it does NOT
  render its own table.
- `POST /scores` — upsert a snapshot by username (last write wins). Body:
  `{username, learned_words, introduced_words, total_reviews, overall_accuracy,
  retention_estimate?, streak_days?}`. `learned_words` is the rank metric.
- `GET /leaderboard` — ranked rows (`learned_words` desc, accuracy tiebreak,
  1-based `rank`). Used by the app's own page; this repo generally does NOT need
  to call it (the page does).
- `GET /health` — liveness.

**Still TODO (human, one-time):** push `gre_leaderboard` to GitHub → Render
"New + → Blueprint" (reads its `render.yaml`) → deploy → copy the resulting
`https://<name>.onrender.com` URL. That URL becomes `GRE_LEADERBOARD_URL` (for
the backend sync) and the "View leaderboard" link target in the frontend below.

---

## Part B — Main app backend (`backend/`)

### Task B1: Add leaderboard config + persisted identity (username + token)

**Objective:** Opt-in config for the remote URL/timeout (env), PLUS a persisted per-learner identity — the display `username` (user-editable) and a secret `token` (generated once, never shown). Identity lives in the learner **settings table**, NOT in env, because the username is edited in the UI and the token must persist across restarts.

**Design rationale (do not skip):**
- `GRE_LEADERBOARD_URL` and timeout are deployment config → env (`config.py`).
- `username` is user data edited in the app → the `LearnerSettings` row.
- `token` is a generated secret tied to this install → also the `LearnerSettings` row, created once (e.g. `secrets.token_urlsafe(32)`) the first time it's needed, then reused. Never regenerate it (regenerating orphans the user's leaderboard identity).

**Files:**
- Modify: `backend/app/config.py:52` (after tutor settings) — URL + timeout only.
- Modify: the learner settings model + `settings_service` (find with `search_files("class LearnerSettings", path="backend/app")` and `settings_service.py`) — add `leaderboard_username: str = ""` and `leaderboard_token: str = ""` columns.
- Create: Alembic migration adding the two columns (follow the pattern in `backend/alembic/versions/`).
- Modify: `backend/.env.example` (document `GRE_LEADERBOARD_URL`, `GRE_LEADERBOARD_TIMEOUT_SECONDS`).
- Test: `backend/tests/test_config.py` + a settings-service test.

**Step 1: Write failing tests:** (a) `config.py` defaults `leaderboard_url == ""` and `leaderboard_enabled` is True only when URL non-empty; (b) settings-service `get_or_create_leaderboard_token(session)` returns a stable token (same value on second call) and creates one if absent; (c) username defaults to empty and is updatable via the settings service.

**Step 2: Run** `cd backend && python -m pytest tests/test_config.py -v` — expect FAIL.

**Step 3: Implement:**
```python
# config.py — deployment config only (NOT identity)
leaderboard_url: str = Field(default="")
leaderboard_timeout_seconds: float = Field(default=10.0, gt=0, le=120)

@property
def leaderboard_enabled(self) -> bool:
    return bool(self.leaderboard_url.strip())
```
Add `leaderboard_username` + `leaderboard_token` columns to `LearnerSettings` (both default `""`), a migration, and a settings-service helper `get_or_create_leaderboard_token(session) -> str` that lazily generates `secrets.token_urlsafe(32)` once and persists it. Username getter/setter goes through the existing settings update path.

**Step 4: Run** the tests — expect PASS.

**Step 5: Commit**
```bash
git add backend/app/config.py backend/app/**/settings* backend/alembic/versions backend/.env.example backend/tests
git commit -m "feat(config): leaderboard url + persisted username/token identity"
```

### Task B2: Leaderboard client service

**Objective:** A thin, failure-tolerant client that builds a snapshot from metrics and POSTs it to the remote service.

**Files:**
- Create: `backend/app/leaderboard/__init__.py`
- Create: `backend/app/leaderboard/service.py`
- Test: `backend/tests/leaderboard/test_service.py`

**Step 1: Write failing test:** with a fake `MetricsReport` and a mocked httpx client, `LeaderboardService.sync(username=..., token=...)` posts the derived payload (INCLUDING `token`) to `{url}/scores` and returns a success result. A **409** response returns a `name_taken` failure result (NOT a crash) so the UI can prompt for a new name. Other HTTP errors / network-down / timeout return a generic failure WITHOUT raising. Blank username OR blank token returns a "not configured" failure without making a request.

**Step 2: Run** `cd backend && python -m pytest tests/leaderboard/test_service.py -v` — expect FAIL.

**Step 3: Implement** `LeaderboardService`:
- Constructor takes `base_url`, `timeout`, and an injectable http client (default `httpx.Client`) so tests can pass a fake.
- `build_payload(report, username, token) -> dict` mapping: `username`, `token`, `learned_words=sum(g.done for g in report.group_completion)`, `introduced_words=report.introduced_words`, `total_reviews=report.total_reviews`, `overall_accuracy=report.overall_accuracy.accuracy or 0.0`, `retention_estimate=report.retention_estimate`, `streak_days=<derived>`.
  - `learned_words` is the mastered/Done count — the primary rank metric. It is summed from the per-group `done` field the report already computes (`GroupCompletion.done` = introduced review cards not currently due). Do NOT invent a separate query; reuse `report.group_completion`.
- Derive `streak_days` from `report.daily_activity`: count back from today over consecutive days with `reviews > 0`. If awkward, set 0 and leave a TODO (see open questions).
- `sync(...)` distinguishes outcomes and NEVER raises: returns a result dataclass `{"ok": bool, "detail": str, "name_taken": bool}`. `name_taken=True` specifically when the response is HTTP 409. Catches `httpx.HTTPError` for network/timeout → generic failure. NEVER log the token.

**Step 4: Run** the test — expect PASS.

**Step 5: Commit**
```bash
git add backend/app/leaderboard backend/tests/leaderboard
git commit -m "feat(leaderboard): backend sync client service"
```

### Task B3: `POST /api/v1/leaderboard/sync` endpoint

**Objective:** Expose a route the frontend calls to push the current snapshot.

**Files:**
- Create: `backend/app/api/v1/leaderboard.py`
- Modify: wherever v1 routers are registered (find with `search_files("include_router", path="backend/app/api")`)
- Modify: `backend/app/api/v1/schemas.py` (add `LeaderboardSyncResponse` with fields `ok: bool`, `detail: str`, `name_taken: bool`)
- Test: `backend/tests/api/test_leaderboard.py`

**Step 1: Write failing test:** with `GRE_LEADERBOARD_URL` set, a username saved in settings, and the outbound client mocked, `POST /api/v1/leaderboard/sync` returns 200 `{ok: true}`. When the remote returns 409, the endpoint returns 200 `{ok: false, name_taken: true, detail: "..."}` (a normal result the UI acts on, NOT a 5xx). With leaderboard disabled (empty URL), 200 `{ok: false, detail: "leaderboard disabled"}`. With a blank username in settings, `{ok: false, detail: "set a username first"}`.

**Step 2: Run** `cd backend && python -m pytest tests/api/test_leaderboard.py -v` — expect FAIL.

**Step 3: Implement** the router: read `leaderboard_username` from settings and get-or-create the persisted `leaderboard_token` (Task B1 helper); build the `MetricsReport` via `MetricsService(session, clock=clock).report()`; construct `LeaderboardService` from `settings.leaderboard_url`/timeout; call `sync(username=..., token=...)` and map its result into `LeaderboardSyncResponse`. Short-circuit to a no-op response when `not settings.leaderboard_enabled` or username blank. Register the router next to the analytics router. The endpoint MUST NOT return or log the token.

**Step 4: Run** the test — expect PASS, then run the contract/OpenAPI drift check per `docs/VALIDATION.md` (a new route changes the schema — regenerate/refresh the frontend client if the repo checks that).

**Step 5: Commit**
```bash
git add backend/app/api/v1/leaderboard.py backend/app/api/v1/schemas.py backend/tests/api/test_leaderboard.py
git commit -m "feat(api): POST /leaderboard/sync endpoint"
```

---

### Task B4: Expose leaderboard username in plan settings GET/PUT

**Objective:** Let the frontend read and edit the display username through the existing settings endpoint (no separate endpoint, no env). The **token is never exposed** — only the username.

**Files:**
- Modify: `backend/app/api/v1/analytics.py` (the `GET`/`PUT /analytics/plan/settings` handlers) + `backend/app/api/v1/schemas.py` (`StudyPlanOut`/`StudyPlanUpdate`).
- Test: `backend/tests/api/test_analytics.py`.

**Step 1: Write failing test:** `GET /analytics/plan/settings` includes `leaderboard_username` (empty by default); `PUT` with `{leaderboard_username: "alice"}` persists it and echoes it back; the response NEVER contains the token.

**Step 2: Run** `cd backend && python -m pytest tests/api/test_analytics.py -v` — expect FAIL.

**Step 3: Implement** add `leaderboard_username` to `StudyPlanOut` and an optional `leaderboard_username` to `StudyPlanUpdate`; wire through `update_plan`/settings service. Do not add the token to either schema.

**Step 4: Run** — expect PASS.

**Step 5: Commit**
```bash
git add backend/app/api/v1/analytics.py backend/app/api/v1/schemas.py backend/tests/api/test_analytics.py
git commit -m "feat(api): expose editable leaderboard username in plan settings"
```

---

## Part C — Main app frontend (`frontend/`)

### Task C1: Frontend leaderboard API client

**Objective:** A typed function to trigger a score sync, plus a helper exposing the deployed leaderboard page URL. **No table fetching** — the deployed app renders the table; this repo only pushes scores and links out.

**Files:**
- Create: `frontend/src/api/leaderboard.ts`
- Modify: env types — add `VITE_LEADERBOARD_URL` (check `frontend/src/vite-env.d.ts` or equivalent)
- Test: `frontend/src/api/leaderboard.test.ts`

**Step 1: Write failing test** (Vitest) mocking fetch: `syncScore()` POSTs to the backend `/api/v1/leaderboard/sync` and returns `{ok, name_taken, detail}`; `leaderboardPageUrl()` returns `VITE_LEADERBOARD_URL` when set and `null` when unset (unset => hide the section).

**Step 2: Run** `cd frontend && npx vitest run src/api/leaderboard.test.ts` — expect FAIL.

**Step 3: Implement** `leaderboard.ts` with a `SyncResult` type (`{ok: boolean; name_taken: boolean; detail: string}`), `syncScore(signal?)` (goes through the existing API client, same base as analytics), and `leaderboardPageUrl(): string | null`. There is NO `fetchLeaderboard` and NO `LeaderboardRow` type here — the deployed app owns rendering. The token is backend-only; the frontend never sees or sends it.

**Step 4: Run** — expect PASS.

**Step 5: Commit**
```bash
git add frontend/src/api/leaderboard.ts frontend/src/api/leaderboard.test.ts
git commit -m "feat(fe): leaderboard sync client + page url helper"
```

### Task C2: Leaderboard section on the Progress page (username + sync + link)

**Objective:** Below plan settings, show: a **username field** (bound to plan settings), a "Sync my score" button, and a "View leaderboard →" link to the deployed app. On a `name_taken` sync result, prompt the user to choose a different username. Hide the whole section when `VITE_LEADERBOARD_URL` is unset. **No table** is rendered in this app.

**Files:**
- Create: `frontend/src/features/progress/LeaderboardSection.tsx`
- Modify: `frontend/src/features/progress/ProgressPage.tsx:357-360` (add after Plan settings)
- Modify: `frontend/src/api/analytics.ts` (plan-settings types now include `leaderboard_username`)
- Test: `frontend/src/features/progress/LeaderboardSection.test.tsx`

**Step 1: Write failing test:** when `leaderboardPageUrl()` returns a URL, the section renders (a) a username `TextField` prefilled from plan settings, (b) a "Sync my score" `Button`, (c) an anchor to the page URL (`target="_blank"`, `rel="noopener noreferrer"`, `data-testid="leaderboard-link"`). Clicking "Sync my score" first saves the username (PUT plan settings) then calls `syncScore`; on `name_taken` it shows an inline error like "That name's taken — pick another" and focuses the field; on `ok` it shows success. When `leaderboardPageUrl()` returns `null`, the component renders nothing.

**Step 2: Run** `cd frontend && npx vitest run src/features/progress/LeaderboardSection.test.tsx` — expect FAIL.

**Step 3: Implement** `LeaderboardSection` with React Spectrum (`TextField` for username, `Button` for sync, `Link`/anchor for the external page) and TanStack Query: a `useMutation` that (1) PUTs the username to plan settings, then (2) calls `syncScore`, and surfaces `name_taken` vs `ok` vs generic-error as a Spectrum inline status/`ContextualHelp`. Append it in `ProgressPage` after Plan settings with a `<Divider>` + `<Heading level={3}>Leaderboard</Heading>`. Keep it small — no table, no ranking logic here.

**Step 4: Run** — expect PASS.

**Step 5: Commit**
```bash
git add frontend/src/features/progress/LeaderboardSection.tsx frontend/src/features/progress/ProgressPage.tsx frontend/src/api/analytics.ts frontend/src/features/progress/LeaderboardSection.test.tsx
git commit -m "feat(fe): leaderboard username + sync + view link on progress page"
```

### Task C3: Wire env vars through Docker/compose

**Objective:** Let users configure the URLs without touching source. (Username is NOT an env var — it lives in settings, editable in the UI per Task B4/C2.)

**Files:**
- Modify: `docker-compose.yml` (backend env: `GRE_LEADERBOARD_URL`; pass a build arg for frontend `VITE_LEADERBOARD_URL`)
- Modify: `infra/frontend.Dockerfile` (accept `VITE_LEADERBOARD_URL` build arg before `npm run build`)
- Modify: `backend/.env.example` (already touched in B1 — ensure it's documented)

**Step 1:** Add to compose `backend.environment`:
```yaml
GRE_LEADERBOARD_URL: ${GRE_LEADERBOARD_URL-}
```
**Step 2:** In `infra/frontend.Dockerfile`, add `ARG VITE_LEADERBOARD_URL` and `ENV VITE_LEADERBOARD_URL=$VITE_LEADERBOARD_URL` before `RUN npm run build`; pass it from compose via `build.args`.

**Step 3: Verify** `docker compose config` renders the new vars without error.

**Step 4: Commit**
```bash
git add docker-compose.yml infra/frontend.Dockerfile
git commit -m "chore(infra): plumb leaderboard env vars through compose"
```

---

## Part D — Validation & docs

### Task D1: Full quality gates

Run every relevant gate per `docs/VALIDATION.md` and capture real output:
- Leaderboard app: already validated in its own repo `gre_leaderboard` (ruff + mypy + 18 pytest passing, live smoke test). Not part of this repo's gates.
- Backend: `cd backend && ruff check . && mypy app && python -m pytest -v`
- Frontend: `cd frontend && npm run lint && npm run build && npx vitest run`
- Contract/OpenAPI drift check (the new `/leaderboard/sync` route changes the schema).

Store any required artifacts under `artifacts/<task-id>/`.

### Task D2: Docs sync

**Files:**
- Modify: `docs/PRODUCT.md` — move "leaderboard" out of undifferentiated "social features"; document it as an opt-in, friends-only feature with its identity model (editable username + per-install secret token; no accounts/login; names are claimable and collision-guarded).
- Modify: `docs/ARCHITECTURE.md` — add a short "Leaderboard" subsection: separate app/repo owns the web page + API, own DB, token-guarded upsert, derived snapshot, never writes learner state, main app hard-degrades to no-op when unconfigured.
- Consider a `tasks/backlog.yaml` entry so this tracks through the repo's own task harness (IDs, deps, acceptance, validation commands) per AGENTS.md.

---

## Files likely to change (summary)

New (all in THIS repo — the leaderboard app itself is NOT here, it's the separate `gre_leaderboard` repo):
- `backend/app/leaderboard/{__init__,service}.py` + `backend/tests/leaderboard/`
- `backend/app/api/v1/leaderboard.py` + `backend/tests/api/test_leaderboard.py`
- `frontend/src/api/leaderboard.ts` (+ test)
- `frontend/src/features/progress/LeaderboardSection.tsx` (+ test) — sync button + external link, NO table

Modified:
- `backend/app/config.py`, `backend/.env.example`, `backend/tests/test_config.py`
- `backend/app/` learner-settings model + `settings_service` (add `leaderboard_username`, `leaderboard_token`) + new Alembic migration
- `backend/app/api/v1/analytics.py` (username in plan settings GET/PUT), `backend/app/api/v1/schemas.py` + v1 router registration
- `frontend/src/features/progress/ProgressPage.tsx`, `frontend/src/api/analytics.ts`, env typings
- `docker-compose.yml`, `infra/frontend.Dockerfile`
- `docs/PRODUCT.md`, `docs/ARCHITECTURE.md`, `tasks/backlog.yaml`

## Risks, tradeoffs, open questions

- **Render free-tier cold starts** (~30–60s idle spin-up). Fine for friends; document it. If unacceptable later, a small always-on host is the fix.
- **Anti-spoof is a per-learner token, not real accounts.** The token is generated once and persisted in the learner settings row; it proves ownership of a username so a stranger can't overwrite someone's score. A user who wipes their local DB loses their token and therefore their claim on that name (they'd pick a new one, or another person could then claim the freed name). Acceptable for a friend group; note it. Do NOT add real login.
- **Token handling:** never log it, never expose it via any API/response/UI. It only travels backend → leaderboard `POST /scores`. Enforce in tests (Task B2/B4 assert it's absent from responses).
- **`streak_days` derivation** may need the settings timezone (same logic analytics already uses). If deriving cleanly is more than a couple minutes, ship v1 without it and add a follow-up task.
- **OpenAPI contract gate** will flag the new sync route + the settings-schema change — regenerate the client per repo convention.
- **CORS wildcard on the leaderboard service** is intentional (public read, no secrets) but should be a conscious, commented choice.
- **Adversarial pass (AGENTS.md step 9)** before closing any harness task: verify no learner-state writes leak into the leaderboard path, the study flow still works with the service down, and docs match code.
