# Product specification

## Goal

Turn a fixed GRE vocabulary catalog into a daily routine that teaches intuition and retains words through adaptive review.

## User-facing piles

- Not Done: never introduced.
- Revision: learning/relearning, due, or overdue.
- Done: introduced and not currently due.

These are derived views over one scheduler state, not independently mutable lists.

## Core journeys

### Dashboard

Show new words planned today, reviews due/overdue, completion progress, streak/last activity, ahead/behind status, and one sourced or clearly generated motivation card.

### Learn

Show the next catalog word; the learner types what they think it means (blind recall, before any reveal). An LLM judge grades that understanding against the curated definition, producing the FSRS grade (Again/Hard/Good/Easy) — the learner never self-scores. Then reveal the curated definition, examples, etymology, relations, the judge's correction, and a reactive tutor explanation of the specific gap; create the first schedule from the judge's grade.

### Review

Prioritize learning/relearning and overdue items. The learner types their current understanding; the judge grades it and that grade drives the schedule. Store the typed understanding, the judge verdict (grade + correction), and the append-only attempt; incorrect understandings enter relearning. If the judge is unavailable the attempt is recorded ungraded and the schedule is left unchanged (no self-scoring fallback).

### Tutor

The reactive tutor runs automatically after grading to explain the specific gap the judge found (what was wrong, why, an example, a memory hook), grounded only in curated facts and clearly labeled generated. Optional on-demand actions for one word: explain simply, explain sourced etymology, create generated examples, contrast a confusable word, create a mnemonic, or quiz the learner. The study flow must work if the tutor/judge model is unavailable.

### Progress and plan

Show counts, recent accuracy, retention estimate, confidence distribution, group completion, weak words, and confusion pairs. Compare actual progress to configurable study days and target pace. Messaging is factual and non-punitive.

## Experience requirements

- Responsive desktop and mobile layouts.
- Keyboard-completable learn/review flow.
- React Spectrum components/tokens; no parallel ad-hoc design system.
- Explicit loading, empty, offline, source-missing, model-unavailable, and error states.
- Preserve an interrupted session safely.
- Clearly distinguish imported facts, sourced enrichment, and generated pedagogy.

## MVP

- Local single-user web app.
- Catalog import and provenance.
- Derived piles and FSRS scheduling.
- Learn/review sessions and append-only history.
- Dashboard and basic analytics.
- Sourced etymology/lexical relations.
- Optional bounded local tutor.
- In-app study plan/motivation.
- Backup/export and restore.
- Optional, opt-in shared leaderboard (see below).

## Shared leaderboard (opt-in)

A deliberately small, friends-only feature that layers on top of the
single-user MVP without compromising it:

- **Opt-in and decoupled.** Disabled unless a leaderboard URL is configured;
  when off, the UI hides the section and the sync endpoint is a no-op. The core
  study flow never depends on it and keeps working with the network down.
- **Derived, read-only projection.** The synced snapshot (learned/introduced
  words, reviews, accuracy, retention, streak) is derived from existing metrics;
  the leaderboard never writes learner state. Rank is by *mastered* (Done) words.
- **No login — a per-learner token instead.** The learner picks a display name
  and the local app generates a secret token once, proving name ownership so a
  stranger can't overwrite their score. Non-goals: no accounts/passwords; names
  are claimable and collision-guarded (a taken name is rejected, pick another).
- **The table lives elsewhere.** A separate, standalone service owns and renders
  the ranked page; this app only pushes scores and links out to it.

## Deferred

- Native mobile clients.
- Multiple users / broader social features (beyond the opt-in leaderboard above).
- Remote/public hosting and authentication.
- External push/email/SMS reminders.
- Full GRE quantitative/verbal preparation.
- Unrestricted tutor web browsing.

## Core acceptance scenario

A clean checkout can start locally, import a deterministic fixture, display all three piles, learn a word by typing an understanding that the judge grades, advance controlled time until it is due, review it (correctly or incorrectly) via another judged understanding, show the resulting pile/history, restart services, and retain state. Playwright covers this journey at desktop and mobile widths with screenshots, using a deterministic fake judge.
