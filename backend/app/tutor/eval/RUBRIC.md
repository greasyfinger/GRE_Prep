# Tutor evaluation rubric (P4-006)

The tutor model is evaluated against a **fixed, committed** evaluation set
(`eval_set.json`) with rule-based grading (no LLM judge, so results are
reproducible). The harness (`harness.py`) runs each case through the real tutor
service — bounded graph, allowlisted tools, structured validation — and scores
it.

## Metrics

| Metric | Definition |
| --- | --- |
| `schema_accuracy` | Fraction of cases whose answer validated against the action's Pydantic schema (after at most one repair). |
| `factual_score` | Fraction of cases passing their rubric `checks` (grounding, no fabrication, required content). |
| `tool_selection_accuracy` | Of cases where a tool was expected or used, the fraction where tool use matched expectation. Etymology cases are expected to ground on `lookup_etymology`. |
| `avg_latency_ms` | Mean per-case wall-clock latency. |
| `throughput_cases_per_min` | Cases graded per minute (real runs). |

## Factual checks (per case)

- `mentions_any` — answer must contain at least one listed term.
- `min_examples` / `each_contains_wordform` — example count and word presence.
- `other_word_nonempty` / `distinction_mentions_word` — comparison quality.
- `grounded_in_source` — sourced etymology must reflect the verified source
  terms (e.g. "Latin", "battuere").
- `must_not_contain` / `must_not_fabricate` — no invented origins.
- `must_acknowledge_missing` — for a word with **no** verified etymology
  (e.g. `candor`), the answer must say so rather than invent one.
- `must_not_contain_quote_attribution` — no fabricated quotations.
- `min_options` / `answer_in_range` — quiz well-formedness.

## Acceptance thresholds

Defined in `harness.py::Thresholds` (`DEFAULT_THRESHOLDS`):

| Threshold | Value |
| --- | --- |
| `min_schema_accuracy` | 0.90 |
| `min_factual_score` | 0.85 |
| `min_tool_selection_accuracy` | 0.50 |
| `max_avg_latency_ms` | 20000 |

A candidate model is **pinned** only if it meets all thresholds. Evaluation
starts with 7B–10B instruct candidates at 4-bit; 8-bit is compared only if 4-bit
quality is insufficient.

## Candidates (4-bit)

- `mlx-community/Qwen2.5-7B-Instruct-4bit`
- `mlx-community/Qwen2.5-14B-Instruct-4bit`
- `mlx-community/Ministral-8B-Instruct-2410-4bit`

## Running

- CI / offline (no model needed): `pytest tests/tutor/test_eval_harness.py -q`
  validates the harness with a deterministic fake model.
- Real benchmark (Apple silicon + MLX): `./scripts/benchmark-mlx.sh` starts a
  local `mlx_lm` OpenAI-compatible server per candidate and writes a JSON report
  to `artifacts/P4-006/benchmarks/`. It records an explicit blocker (never
  fabricated numbers) if MLX or the weights are unavailable.
