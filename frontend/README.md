# GRE Prep frontend

Vite + React + TypeScript app using Adobe React Spectrum.

## Setup

```bash
npm install
```

## Develop

```bash
npm run dev      # Vite dev server at http://127.0.0.1:5173 (/api proxied to backend)
```

Set `VITE_BACKEND_PROXY` to point the dev proxy at a non-default backend origin.

## Quality gates

```bash
npm run lint            # ESLint (flat config, 0 warnings)
npm run test -- --run   # Vitest
npm run build           # tsc project build + vite build
```

## Structure

```text
src/
  api/          typed fetch client + endpoint helpers
  app/          providers, router bridge, responsive AppShell, routes
  components/   shared accessible state components (loading/empty/error/offline)
  features/     dashboard, learn, review (fleshed out in later tasks)
  test/         Vitest setup + provider-aware render helper
```
