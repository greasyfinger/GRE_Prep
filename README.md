# GRE Vocabulary Tutor

A local-first adaptive GRE vocabulary tutor with a FastAPI backend, Adobe React Spectrum frontend, SQLite persistence, curated lexical sources, and an optional local MLX tutor.

This repository currently contains the implementation harness and dependency-aware backlog for a long-running coding agent.

## Start an agent run

```bash
cd /Users/narotamn/gitme/gre_prep
python3 scripts/taskctl.py ready
```

Select one ready task, then:

```bash
python3 scripts/taskctl.py start P0-001
# implement and validate
python3 scripts/taskctl.py note P0-001 "validation evidence"
python3 scripts/taskctl.py complete P0-001
```

See:

- `AGENTS.md` — mandatory agent protocol and invariants
- `docs/PRODUCT.md` — journeys and scope
- `docs/ARCHITECTURE.md` — system boundaries
- `docs/SOURCES.md` — vocabulary and enrichment provenance
- `docs/VALIDATION.md` — quality gates and Playwright strategy
- `tasks/backlog.yaml` — editable task graph
- `tasks/README.md` — task schema and commands

## Recommended long-running invocation

```bash
cd /Users/narotamn/gitme/gre_prep
hermes --yolo
```

Then instruct the agent to follow `AGENTS.md`, repeatedly select ready tasks, implement them, validate them, and stop on a genuine blocker or when the requested milestone is complete.
