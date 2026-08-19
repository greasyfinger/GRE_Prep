# Long-running agent prompt

Copy this prompt into a long-running Hermes session started from this repository:

```text
Read AGENTS.md, README.md, docs/PRODUCT.md, docs/ARCHITECTURE.md, docs/SOURCES.md, docs/VALIDATION.md, docs/DECISIONS.md, tasks/README.md, and tasks/backlog.yaml.

Implement milestone M1 Core Vertical Slice, including its prerequisite M0 Foundation tasks. Use `python3 scripts/taskctl.py ready` to select the highest-priority ready task and work on exactly one task at a time. For each task: mark it started, implement the complete behavior, add tests, run every listed validation command plus relevant quality gates, save required Playwright screenshots/traces under `artifacts/<TASK-ID>/`, record real evidence with `taskctl.py note`, and mark complete only when all acceptance criteria pass.

Continue selecting ready tasks until all M0 and M1 tasks are completed. Do not stop after scaffolding or plans. Do not fabricate output. If a command fails, diagnose and fix it. If a genuine external blocker cannot be resolved, mark the task blocked with the exact reason and continue any independent ready tasks. Keep changes inside this repository. Use deterministic fixtures and fake tutor/source responses in normal tests. Do not commit downloaded third-party datasets, secrets, databases, model weights, or artifacts.

Use repository Playwright tests for repeatable browser validation. If a Playwright MCP is configured, you may use it for exploratory screenshots, but encode relied-upon behavior in tests.

At the end, run all M1 validation gates, report completed/blocked task IDs, exact command results, and artifact paths.
```

After M1 is reviewed, replace `M1 Core Vertical Slice` with `M2 Enrichment and Tutor`, and then later `M3 Full MVP`.
