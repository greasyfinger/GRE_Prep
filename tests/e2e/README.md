# End-to-end browser tests

Playwright suite covering the core vertical slice at desktop (1440×900) and
mobile (390×844).

## Prerequisites

- Backend venv created and installed (`backend/.venv`), see `backend/README.md`.
- Frontend built (`cd frontend && npm run build`) — the preview server serves
  `dist`.
- E2E deps + browser:

```bash
npm --prefix tests/e2e install
npm --prefix tests/e2e run install:browsers
```

## Run

```bash
npm --prefix tests/e2e run test        # critical journeys (desktop + mobile)
npm --prefix tests/e2e run test:a11y   # axe accessibility checks + keyboard flow
```

Playwright launches both services itself:

- backend on `127.0.0.1:8099` with a **fresh seeded SQLite DB** (migrated +
  `import-fixture`) and `GRE_ENABLE_TEST_CLOCK=1` so tests can freeze/advance
  the server clock and reset learner progress between tests;
- the built frontend via `vite preview` on `127.0.0.1:4173`, proxying `/api` to
  the backend.

## Determinism

- Server clock is frozen at a fixed instant and advanced explicitly through the
  test-only `/api/v1/testsupport/clock/*` endpoints (only mounted when
  `GRE_ENABLE_TEST_CLOCK` is set — never in production).
- Each test resets learner progress via `/api/v1/testsupport/reset-progress`.
- Animations are disabled via `--force-prefers-reduced-motion`.

## Evidence

- Named checkpoint screenshots: `tests/e2e/screenshots/` (gitignored).
- Traces (`trace: 'on'`): `tests/e2e/test-results/*/trace.zip`.
- Archived for review under `artifacts/P3-004/playwright/`.
