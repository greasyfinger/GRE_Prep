# Task backlog

`backlog.yaml` is the editable dependency graph. `state.json` contains execution state and evidence; it is initialized by `taskctl.py` and may be committed so another agent can resume.

## Task schema

```yaml
- id: P2-001
  title: Implement scheduler adapter
  phase: 2
  workstream: learning
  priority: 10
  depends_on: [P1-004]
  description: Short bounded objective.
  acceptance:
    - Observable completion condition.
  validation:
    - Exact command that proves behavior.
  artifacts: []
```

Statuses are `pending`, `in_progress`, `blocked`, and `completed`. Readiness is derived: a pending task is ready when all dependencies are completed.

## Commands

```bash
python3 scripts/taskctl.py validate
python3 scripts/taskctl.py list
python3 scripts/taskctl.py ready
python3 scripts/taskctl.py show P0-001
python3 scripts/taskctl.py start P0-001
python3 scripts/taskctl.py note P0-001 "pytest ... passed"
python3 scripts/taskctl.py block P0-001 "specific blocker"
python3 scripts/taskctl.py unblock P0-001
python3 scripts/taskctl.py complete P0-001
python3 scripts/taskctl.py add tasks/new-task.yaml
```

`add` accepts one task mapping or a list of task mappings and rejects duplicate IDs, unknown dependencies, cycles, or missing acceptance/validation fields.

## Long-running milestone prompt

Use a bounded milestone, not “build forever”:

```text
Read AGENTS.md and the project docs. Work through every ready task required for milestone M1 Core Vertical Slice. Select one task at a time with scripts/taskctl.py, implement it, run its validation plus relevant quality gates, record evidence, and complete it. Continue until the milestone is complete or a genuine external blocker exists. Never claim unexecuted validation. Use Playwright screenshots where required.
```

After M1, issue the same prompt for the next milestone. This keeps autonomous runs reviewable and limits scope drift.
