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

Show the next catalog word; allow an initial recall attempt; reveal definition, examples, etymology, relations, and tutor intuition; collect Again/Hard/Good/Easy; create the first schedule.

### Review

Prioritize learning/relearning and overdue items; support recall, multiple choice, synonym/antonym, and sentence completion; store the response and rating; incorrect items enter relearning.

### Tutor

For one word: explain simply, explain sourced etymology, create generated examples, contrast a confusable word, create a mnemonic, or quiz the learner. The study flow must work if the tutor is unavailable.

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

## Deferred

- Native mobile clients.
- Multiple users/social features.
- Remote/public hosting and authentication.
- External push/email/SMS reminders.
- Full GRE quantitative/verbal preparation.
- LLM-only semantic grading.
- Unrestricted tutor web browsing.

## Core acceptance scenario

A clean checkout can start locally, import a deterministic fixture, display all three piles, learn and rate a word, advance controlled time until it is due, review it correctly or incorrectly, show the resulting pile/history, restart services, and retain state. Playwright covers this journey at desktop and mobile widths with screenshots.
