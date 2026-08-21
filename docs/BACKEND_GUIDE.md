# Backend Guide

> **Start here if you are new to the backend.** This is the map that turns the
> `backend/app/` tree into a mental model you can hold in your head. Read it
> top to bottom once; after that, use the "Reading path" and "Where does X
> live?" tables as a lookup.

The backend is a **local-first FastAPI application** that teaches GRE vocabulary
through spaced repetition. It has one job: take a fixed catalog of words and turn
it into a daily study routine that adapts to how well the learner actually knows
each word.

---

## 1. The one big idea: who owns what

Almost every design decision follows from a strict separation of ownership.
Three different "owners" each control one kind of truth, and **they never reach
into each other's data**:

| Owner | Owns | Lives in | Never touched by |
| --- | --- | --- | --- |
| **Catalog / imports** | The words and their curated facts (definitions, examples, etymology, relations) + full provenance | `app/catalog`, `app/enrichment` | The learner never edits facts; the LLM never invents them |
| **Learner** | Scheduling state, review history, notes, study plan | `app/learning`, `app/analytics` | A catalog reimport can **never** delete or overwrite this |
| **Generated (LLM)** | Explanations, mnemonics, examples, **and grades of the learner's understanding** | `app/tutor` | The LLM never *silently* owns the schedule, piles, or facts |

If you remember only one thing: **the FSRS scheduler owns the schedule math, the
catalog owns the facts, and the LLM only advises.** When those three try to blur,
that is almost always a bug.

### The scheduling vs. grading vs. facts boundary (read this twice)

- **Facts** come from the catalog (curated) and enrichment (sourced Wiktionary /
  WordNet with attribution). They are immutable inputs. The LLM is forbidden
  from inventing them.
- **Scheduling** — *when* a word is shown next — is owned entirely by the FSRS
  adapter (`app/learning/scheduler.py`). Nothing else computes due dates.
- **Grading** — *how well did the learner do* — is the input FSRS needs. This is
  the one place the LLM legitimately participates: an **LLM judge** reads the
  learner's typed understanding, compares it to the curated definition, and
  produces a grade (Again/Hard/Good/Easy). That grade is the FSRS rating.
  **The learner never scores themselves.** The judge's grade is persisted,
  attributable, and human-overridable — so the LLM advises the schedule, it does
  not secretly own it.

> **M4 note:** the judge-driven grading described above is the *target* design
> being built in milestone **M4** (tasks `M4-001`…`M4-009`). If you are reading
> a checkout where `POST /study/reviews` still accepts a client-chosen `rating`,
> that is the pre-M4 self-scoring path being replaced. This guide documents the
> destination and flags the current state inline.

---

## 2. Module map

Everything is under `backend/app/`. Business rules live in **services and pure
functions**, never in route handlers or ORM models.

```text
app/
  config.py          Typed environment settings (GRE_* vars). One source of truth for config.
  main.py            FastAPI application factory + lifespan.
  db/                SQLAlchemy engine/session, Base, mixins (UTC datetime, timestamps).
  catalog/           The words and their curated facts. Import pipeline lives here.
    models.py          ORM: Source, CatalogImport, Word, Definition, Example, Etymology, LexicalRelation
    adapters.py        Fetch + validate raw source data (fixture files today).
    normalize.py       Deterministic normalization + content hashing.
    importer.py        Transactional populate (idempotent, reimport-safe).
    import_cli.py      `python -m app.cli import-fixture ...`
  learning/          The learner's world: scheduling + review history.
    models.py          ORM: LearnerSettings, SchedulerState, StudySession, ReviewEvent, Note
    scheduler.py       FsrsSchedulerAdapter — the ONLY owner of due-date math.
    clock.py           Clock protocol (SystemClock / FixedClock) injected everywhere time matters.
    service.py         StudyService — transactional seam: apply a grade, append a review.
    piles.py           Derived Not Done / Revision / Done views (no separate pile table).
    queue.py           Daily study queue ordering.
    settings_service.py  Read/update LearnerSettings + study plan.
  enrichment/        Sourced facts (Wiktionary/Kaikki etymology, Open English WordNet).
    wiktionary.py, oewn.py, pipeline.py, enrich_cli.py
  tutor/             The LLM layer. LangChain model + bounded LangGraph loop.
    context.py         Builds a minimal, per-word context (no secrets, no history).
    model.py           LangChain OpenAI-compatible model adapter (local MLX server).
    graph.py           Bounded LangGraph StateGraph (<=2 tool calls, allowlisted tools).
    tools.py           The two allowlisted semantic tools + authorization gate.
    schemas.py         Pydantic response schemas (every artifact labeled "generated").
    service.py         TutorService — validation/repair, timeout, cache, graceful fallback.
    eval/              Benchmark harness + rubric for choosing/pinning the model.
  analytics/         Progress, retention, confidence, schedule-drift (study plan).
  operations/        Backup, export, restore.
  api/               Versioned HTTP: /api/v1 routers, problem-details errors, deps.
```

### Object-model conventions (the OO shape)

The code deliberately uses three kinds of object, and keeping them distinct is
the readability rubric every M4 refactor must preserve:

1. **ORM models** (`*/models.py`) — dumb data. They describe tables and
   relationships. **No business logic.**
2. **Adapters** (`scheduler.py`, `catalog/adapters.py`, `tutor/model.py`) — wrap
   an external thing (the `fsrs` package, a data file, a LangChain model) behind
   a small domain interface. The rest of the app depends on the interface, not
   the external library. This is why `fsrs` is imported in exactly one file.
3. **Services** (`*/service.py`) — orchestrate a use case inside one
   transaction. They are the seam the API calls into.

Cross-cutting seams are expressed as **Protocols** (e.g. `Clock`, `TutorModel`)
so tests inject deterministic fakes with no network and no wall-clock.

---

## 3. The review lifecycle (the most important flow)

This is what happens when a learner studies one word. Follow it once and the
rest of the backend makes sense.

### Target (M4) sequence — judge-driven, no self-scoring

```text
Learner types what they think the word means (blind: BEFORE any reveal)
        |
        v
POST /study/reviews { word_id, understanding_text, idempotency_key, mode }   (app/api/v1/study.py)
        |
        v
StudyService.submit_review(...)                                              (app/learning/service.py)
        |
        |-- 1. Idempotency check: has this idempotency_key been seen?
        |        yes -> replay the original ReviewEvent, change nothing. Done.
        |
        |-- 2. JudgeService.grade(understanding_text, curated_definition)     (app/tutor -> judge)
        |        LLM compares understanding to the curated definition.
        |        Returns a JudgeVerdict: grade (again|hard|good|easy) + correction.
        |        If the judge is unavailable/timed out -> "ungraded":
        |            persist the attempt, make NO schedule change, tell the UI.
        |
        |-- 3. Convert verdict.grade (or human_override_grade) -> fsrs Rating
        |
        |-- 4. FsrsSchedulerAdapter.review(state, rating, reviewed_at=now)     (app/learning/scheduler.py)
        |        Computes the new due date, stability, difficulty, state.
        |        THIS is the only place the schedule is computed.
        |
        |-- 5. Append exactly one ReviewEvent (+ linked UnderstandingAttempt)
        |        Append-only. Never updated or deleted.
        |
        v
Response: judge verdict (grade + correction) + new scheduler state + attempt id
```

### Current (pre-M4) sequence — self-scored

Today steps 2–3 are replaced by the client sending a `rating` it chose itself
(the Again/Hard/Good/Easy buttons). Everything else — idempotency, the FSRS
adapter owning the math, the append-only `ReviewEvent` — is already exactly as
above. M4 removes the self-score and inserts the judge.

### Why it is safe

- **Idempotent**: a repeated `idempotency_key` returns the original event and
  makes no further schedule change (handles retries and double-clicks).
- **Append-only**: `ReviewEvent` has no update/delete path in any service; the
  full before/after transition is captured for audit and replay.
- **Clock-injected**: `reviewed_at` comes from an injected `Clock`, so frozen-
  clock tests can prove Again/Hard/Good/Easy transitions deterministically.
- **Graceful when the LLM is down**: the judge failing never blocks study — the
  attempt is recorded ungraded and the schedule is simply left untouched.

---

## 4. Piles and the queue (derived, never stored)

The three user-facing piles are **not tables**. They are queries over the single
`SchedulerState` per word (`app/learning/piles.py`):

- **Not Done** = word has no scheduler state (never introduced).
- **Revision** = state is learning/relearning, OR it is a review card that is
  due/overdue now.
- **Done** = introduced review card that is not currently due.

The daily queue (`app/learning/queue.py`) orders work by risk:
learning/relearning first, then most-overdue reviews, then due-today, then new
cards up to the daily limit. Display limits never hide overdue counts — a
tested invariant.

---

## 5. The tutor / LLM layer

The tutor talks to a **local** OpenAI-compatible MLX server (Qwen2.5-7B-Instruct
-4bit for the current prototype), configured only by URL. It is integrated
through **LangChain**; **LangGraph** runs a bounded tool loop.

- `context.py` builds a minimal per-word context — curated definitions + sourced
  facts only. No learner history, no secrets. Curated / sourced / generated
  fields stay distinguishable.
- `llm.py` is the **shared LangChain seam** — the one place the app talks to the
  model. It exposes an `LlmClient` protocol with two methods: `structured(
  messages, schema)` (single-shot → validated Pydantic object, via LangChain's
  `with_structured_output`) and `generate_with_tools(messages, tools)` (one turn
  that may request an allowlisted tool, via `bind_tools`). `ChatModelClient`
  implements it over `langchain_openai.ChatOpenAI` (lazy, so import never needs a
  running model); `build_chat_client()` returns `None` when no URL is set — the
  graceful-degradation signal. The judge and reactive tutor reuse this seam.
- `graph.py` is a real LangGraph `StateGraph`: `call_model -> (authorize tool ->
  run tool -> sanitize)* -> final`, hard-capped at **two tool calls**. Only two
  allowlisted semantic tools exist (`lookup_etymology`, `lookup_lexical_relations`).
  There is no URL/shell/code/progress-write tool.
- `service.py` wraps the graph with production concerns: LangChain-owned parsing
  (`PydanticOutputParser`) with one repair attempt, a wall-clock timeout, a cache,
  and a **graceful fallback** so a model failure returns an "unavailable" envelope
  instead of raising.
- Every generated artifact carries `content_type="generated"` and a
  `GenerationMeta` (model, revision, quantization, prompt/schema versions,
  source hashes) — provenance the model cannot forge because the server stamps it.

### The judge-driven loop (M4)

Two single-shot components sit on the same seam and define the study loop:

- **Judge** (`judge_service.py`): given the learner's typed understanding + the
  curated definition, returns a `JudgeVerdict` (grade + correction + matched/
  missed points). The grade *is* the FSRS rating — the learner never self-scores.
  Read-only, no tools; unavailable → ungraded (schedule unchanged).
- **Reactive tutor** (`remediation_service.py`): runs *after* the judge and
  explains the specific gap the judge found (what was wrong, why, one example,
  one memory hook), grounded in the curated definition + the judge's correction.
  Read-only, no tools; unavailable → the grade + correction still stand,
  remediation is omitted. The six legacy actions become optional "go deeper"
  calls, not the main loop.

> **M4 note:** the **judge** (grading understanding) is built as an *idiomatic*
> LangChain runnable using structured output (`with_structured_output`), and the
> existing generation tutor is refactored onto that same shared seam (task
> `M4-007`) so there is one consistent LangChain idiom, not two. FakeJudge /
> FakeModel exist **only** for offline CI tests — never for the running prototype.

---

## 6. Reading path for a new engineer

Read these files in this order. Each builds on the previous.

1. `docs/PRODUCT.md` — what we are building and why.
2. `app/config.py` — how the app is configured (all `GRE_*` env vars).
3. `app/learning/models.py` — the learner data model (SchedulerState, ReviewEvent).
4. `app/learning/scheduler.py` — the FSRS adapter; the schedule owner.
5. `app/learning/service.py` — `submit_review`; the review lifecycle in code.
6. `app/api/v1/study.py` — how the HTTP layer calls the service.
7. `app/learning/piles.py` + `queue.py` — how words are selected to study.
8. `app/catalog/models.py` + `importer.py` — where the facts come from.
9. `app/tutor/graph.py` + `service.py` — the bounded LLM loop and its safety net.
10. `docs/ARCHITECTURE.md` — the system-level picture and key risks.

---

## 7. Where does X live? (quick lookup)

| I want to change... | Go to |
| --- | --- |
| How a due date is computed | `app/learning/scheduler.py` |
| What happens on a review submission | `app/learning/service.py` |
| How understanding is graded | `app/tutor` (JudgeService — M4) |
| The three piles' definitions | `app/learning/piles.py` |
| The daily queue order | `app/learning/queue.py` |
| Word/definition/etymology tables | `app/catalog/models.py` |
| Import rules (idempotent, reimport-safe) | `app/catalog/importer.py` |
| An HTTP route or its errors | `app/api/v1/*.py`, `app/api/errors.py` |
| A config/env var | `app/config.py` |
| Progress / retention / study-plan math | `app/analytics/` |
| Backup / export / restore | `app/operations/` |

---

## 8. Readability rubric (the standard every change is held to)

Later refactors (starting with `M4-007`) and every adversarial review enforce:

- **Small, focused modules.** One responsibility per file. If a file needs a
  "and also" to describe it, split it.
- **Documented public methods.** Every service method and adapter has a
  docstring saying what it owns and what it must never do.
- **OO seams behind protocols.** External libraries and the model live behind an
  interface so tests inject fakes and the dependency is swappable.
- **No dead code.** Remove bespoke plumbing the moment a library provides it
  (this is the core of the tutor refactor: stop hand-rolling what LangChain does).
- **Provenance is never optional.** Facts keep source/license/hash; generated
  content is always labeled and attributable.

If a change makes any row of the "who owns what" table blurrier, it is wrong.
