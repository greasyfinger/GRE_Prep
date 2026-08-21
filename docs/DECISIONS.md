# Decision ledger

## Confirmed

- Responsive local-first web application.
- Python FastAPI backend.
- React TypeScript frontend using Adobe React Spectrum.
- SQLite persistence and Docker support.
- User-facing Not Done, Revision, and Done piles are derived from scheduling state.
- Use a proven FSRS-style scheduler rather than nightly score decrements.
- One-time Vocab Mountain source adapter; raw data is not committed.
- Wiktionary/Kaikki for attributed etymology and Open English WordNet for lexical relations.
- Optional local MLX tutor, at most 10B parameters, starting model evaluation at 4-bit.
- LangChain for model/tools/structured outputs and LangGraph for a bounded tool loop.
- Curated online tools only; no unrestricted browsing.
- Playwright browser validation and screenshots.

## Provisional defaults

- Python 3.12, SQLAlchemy 2, Alembic, Pydantic 2.
- Vite frontend and repository Playwright tests.
- 16K operational model context and at most two source tool calls.
- Localhost-only, single learner, no authentication for initial MVP.
- Learners never self-grade. An LLM judge grades the learner's typed understanding against the curated definition and produces the FSRS rating; the grade is persisted, attributable, and human-overridable. Objective items still auto-grade.
- In-app reminders only in MVP.

## Later inputs, not build blockers

- Test date, study days, target pace, timezone, and reminder time.
- External reminder channel.
- Remote deployment/authentication requirements.
- Exact MLX model revision and final quantization, selected by benchmark.
