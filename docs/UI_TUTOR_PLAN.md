# UI overhaul + tutor betterment plan

Checkpoint before this work: commit 31d9261 (clean revert point). App runs via
Docker; backend/frontend code changes need `docker compose up -d --build <svc>`
to appear in the running app (plain `make up` reuses cached images). e2e serves
prebuilt dist via `vite preview` — `npm run build` before e2e.

## User-stated goals (verbatim intent)
1. Word reveal is cluttered/unreadable. Remove raw Greek/foreign script from
   etymology (Romanize or drop), remove the noisy provenance ("Imported ·
   VocabMountain", "CC-BY-SA-4.0" badges) from the learning flow. Keep multiple
   pronunciations. Clean, easy to follow.
2. Tutor is bad: wants a REPEATED CHAT (multi-turn), not one-shot buttons.
   Mnemonic is harder than the word (low value). Quiz shows options but you
   can't answer/select anything (broken). Make it a chat + tune tools.
3. Overall UI feels haphazard — cohesion pass.
4. Progress: group-wise idea is good but it dumps word lists; make it intuitive
   and make group completion viewable.

## Decisions (made by owner; not up for re-litigation by agents)
- Attribution: DO NOT delete (CC-BY-SA/CC-BY require it). Instead move it OUT of
  the inline learning flow into a subtle, collapsed "Sources" affordance at the
  bottom of the reveal (e.g. a small <details>/disclosure). No per-line badges,
  no "Imported · X" chips inline. Etymology text: strip raw non-Latin script
  (Greek/Cyrillic/etc.) or Romanize; present as plain readable English.
- Tutor: replace the one-shot button panel with a grounded multi-turn CHAT.
  Keep an interactive Quiz mode the learner can actually answer (select an
  option, get right/wrong feedback). Drop Mnemonic as a primary affordance
  (still reachable by asking in chat). Tools stay minimal (etymology only, per
  the 31d9261 fix) — chat answers from grounded context.
- Progress: keep group-wise; make group completion a clear visual (per-group
  progress bars, % introduced/done), and make the raw word tables secondary
  (collapsed or de-emphasized), not the headline.

## Current-state facts (verified in repo)
- WordReveal: frontend/src/features/study/WordReveal.tsx renders inline Badges
  "Imported · {source}" on every definition/example, and SourceAttribution
  under pronunciation/etymology/relations. Etymology text e.text contains raw
  script. Uses React Spectrum (Badge/Content/Divider/Flex/Heading/Text/View).
  SourceAttribution component: frontend/src/features/study/SourceAttribution.tsx.
- Tutor today: one-shot POST /tutor/{slug} {action, instruction} ->
  TutorResponseOut {action, available, cached, response, error}. Actions:
  explain/etymology/examples/compare/mnemonic/quiz. Service:
  backend/app/tutor/service.py (TutorService.generate). Graph:
  backend/app/tutor/graph.py (run_tutor_graph; _TOOL_ACTIONS={"etymology"} only).
  LLM seam: backend/app/tutor/llm.py (structured() + generate_with_tools()).
  Frontend: frontend/src/features/tutor/TutorPanel.tsx (button group) used in
  LearnPage and WordDetailPage. api: frontend/src/api/tutor.ts.
- Progress: frontend/src/features/progress/ProgressPage.tsx (+ AccessibleBarChart,
  MotivationCards, PlanSettingsForm). Group completion already exists as a bar
  chart (GroupCompletionSection) but is buried; weak-words/confusion dump tables.
  analytics API: backend/app/analytics + frontend/src/api/analytics.ts.
- Gates: backend `cd backend && .venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy app && .venv/bin/pytest -q`;
  frontend `cd frontend && npm run lint && npm run build && npm run test -- --run`;
  contract `./scripts/check-openapi.sh`.
- OpenAPI regenerated centrally after backend schema changes:
  `cd backend && python -m app.openapi_export` then `cd frontend && npm run gen:api`.

## Workstreams

### W1. Backend: tutor chat endpoint  [FIRST — frontend chat depends on it]
- Add a grounded multi-turn chat: POST /tutor/{slug}/chat with body
  {messages:[{role:'user'|'assistant', content:str}], } -> {available, reply}
  (a plain text assistant reply; NOT the strict per-action JSON schemas). Ground
  it in the word's TutorContext (definition/etymology/relations) via the system
  prompt; NO tools needed (answer from context) so it's not subject to the
  tool-misfire bug. Bound the history length; wall-clock timeout + graceful
  available=false fallback exactly like TutorService.generate. Reuse LlmClient;
  add a chat method or use generate_with_tools(messages, []) for a free-form turn.
- Keep quiz as a STRUCTURED action (question/options/answer_index already exist
  in schemas.py QuizResponse) so the frontend can render an interactive,
  answerable quiz. No backend change needed for quiz beyond confirming it returns
  answer_index (it does).
- Schemas in backend/app/api/v1/schemas.py: ChatRequest/ChatResponse. Wire route
  in backend/app/api/v1/tutor.py. Tests in backend/tests/tutor + tests/api.
- Do NOT regenerate OpenAPI (done centrally). Gates must pass.

### W2. Frontend: WordReveal cleanup  [parallel, independent]
- Remove inline "Imported · {source}" badges and per-line SourceAttribution from
  the learning flow. Move ALL attribution into ONE collapsed disclosure at the
  bottom: a <details> "Sources & licenses" listing the sources/licenses/links
  that are currently scattered. Nothing removed from data — just relocated.
- Etymology: sanitize e.text to strip/Romanize non-Latin script. Add a helper
  that removes characters outside basic Latin + common punctuation, OR keeps a
  readable "From <lang> <romanized> meaning ..." shape. Simplest acceptable:
  strip parenthetical native-script glosses and leave the readable English.
  Keep it a pure function with unit tests.
- Keep multiple pronunciations with inline audio players (already present) but
  clean: IPA + play control per entry, no big attribution blocks inline.
- Definitions/examples: show part of speech + definition + synonyms cleanly; no
  source chips inline.
- Update WordReveal.test.tsx: attribution now in the disclosure (assert it's
  present but collapsed), no inline "Imported ·" chips, etymology has no raw
  Greek. Files: WordReveal.tsx (+ test), may add a small ety-sanitize util +test.
  Do NOT touch tutor or progress files.

### W3. Frontend: Tutor -> grounded chat + interactive quiz  [after W1]
- Replace TutorPanel.tsx button-only UI with a CHAT: a scrollable message list +
  an input box; calls POST /tutor/{slug}/chat with the running message array;
  renders assistant replies; keeps a small set of quick-prompt chips (e.g.
  "Explain simply", "Give an example", "Etymology") that just seed a user
  message into the chat. Graceful fallback when available=false.
- Interactive Quiz: a separate "Quiz me" affordance that calls the existing
  quiz action (POST /tutor/{slug} {action:'quiz'}) and renders question +
  selectable options; on select, reveal correct/incorrect using answer_index.
  This is the one structured action kept.
- Drop Mnemonic/Compare as primary buttons (reachable via chat prompt).
- api: frontend/src/api/tutor.ts add sendChat(slug, messages). Types come from
  regenerated schema.d.ts (done centrally before this starts).
- Update TutorPanel.test.tsx. TutorPanel is used in LearnPage + WordDetailPage;
  keep the prop (slug) stable so both keep working. Do NOT touch WordReveal or
  progress.

### W4. Frontend: Progress rework  [parallel, independent]
- Lead with an intuitive, at-a-glance layout: plan status + a clear GROUP grid
  where each group shows a progress bar (% introduced and % done of its total),
  viewable/scannable. Make group completion the headline of the page, not a
  buried chart.
- De-emphasize raw tables: put weak-words and confusion-pairs behind
  disclosures or lower on the page; keep accuracy/retention as compact stat
  tiles. Keep everything sourced from the existing analytics API (metrics has
  group_completion[{group_number,total,introduced,done,introduced_fraction}]).
- Update ProgressPage.test.tsx. Files: ProgressPage.tsx (+ maybe a GroupGrid
  component + test). Do NOT touch tutor or WordReveal.

### W5. Frontend: UI cohesion pass  [LAST, after W2+W3+W4 land]
- One consistent visual language across AppShell + all pages: consistent card
  styling, spacing scale, headings, button hierarchy, max-width/rhythm. Fix the
  "haphazard" feel (e.g. the overlapping tutor buttons, inconsistent card
  borders). Keep React Spectrum tokens; no ad-hoc design system. Should be
  mostly styling/layout, minimal logic. Re-run all frontend gates + e2e
  responsive/a11y.

## Integration (owner-run, after all waves)
- Regenerate OpenAPI + TS types; check-openapi.sh no drift.
- Full validate-all (backend + frontend + contract + security + offline).
- Rebuild docker images, bring stack up, verify live via API + a real click-through.
- e2e: update/extend specs for the new tutor chat + quiz + cleaned reveal;
  Playwright green (desktop+mobile).

## Rules for every agent
- Match React Spectrum + existing conventions; no new design system.
- Add/adjust tests for every behavior change; paste real gate output.
- Do NOT git commit. Do NOT regenerate OpenAPI (central). Report exact files,
  new endpoints/props/testids, and any decisions so downstream stays aligned.
- Never fabricate results; if blocked by a real bug, report it.
