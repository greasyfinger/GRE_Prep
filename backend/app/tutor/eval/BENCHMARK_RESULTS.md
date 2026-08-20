# MLX tutor benchmark results (P4-006)

A **real** MLX benchmark was executed on Apple silicon (arm64 macOS) using the
committed harness and evaluation set. This is genuine inference output, not
fabricated. Full per-run JSON is written to (git-ignored)
`artifacts/P4-006/benchmarks/`; the metrics in this file are transcribed
verbatim from that report.

## Run

- Runtime: `mlx-lm` 0.31.3, `mlx` 0.32.1, served via `mlx_lm server` on
  `127.0.0.1:8080` (OpenAI-compatible), driven through the production tutor
  service (bounded LangGraph loop + allowlisted tools + structured validation).
- Eval set: `eval_set.json` (`tutor-eval-1`), 8 cases, rule-based grading.

## Candidate: `mlx-community/Qwen2.5-7B-Instruct-4bit`

- Model revision (HF sha): not captured by this run — the benchmark CLI records
  whatever `--revision` the driver passes, and `scripts/benchmark-mlx.sh` passes
  the literal `served` (the mlx_lm server does not expose the resolved sha over
  the OpenAI-compatible API). The committed report therefore has
  `model_revision: "served"`; pin the exact sha in a follow-up if a model is
  ever selected.
- Quantization: 4-bit
- Weights on disk: ~4.0 GB. This run did not instrument peak resident memory;
  the harness reports latency/throughput only.

Numbers below are transcribed from the committed run report
`artifacts/P4-006/benchmarks/mlx-community_Qwen2.5-7B-Instruct-4bit.json`
(git-ignored evidence dir; regenerate with `./scripts/benchmark-mlx.sh`).

| Metric | Result | Threshold | Pass |
| --- | --- | --- | --- |
| schema_accuracy | 0.875 | ≥ 0.90 | ❌ |
| factual_score | 0.75 | ≥ 0.85 | ❌ |
| tool_selection_accuracy | 0.125 | ≥ 0.50 | ❌ |
| avg_latency_ms | ~2627 | ≤ 20000 | ✅ |
| throughput | ~23 cases/min | — | — |

**Decision: NOT PINNED.** Qwen2.5-7B-Instruct-4bit is fast and mostly
schema-valid, but fails three thresholds:

1. **Schema (0.875):** one of eight cases (`examples-cogent`) failed to produce
   a valid structured response even after the single repair turn, so it did not
   clear the ≥ 0.90 bar.
2. **Factual (0.75):** it fabricated a plausible-sounding etymology for
   `candor` (which has no verified etymology in our sources) instead of saying
   "no verified etymology available" — the exact failure mode the rubric exists
   to catch.
3. **Tool selection (0.125):** the model calls a lookup tool on almost every
   request, including `explain`/`examples`/`quiz` where no sourced lookup is
   needed. The bounded graph safely caps this at two calls, but the eagerness
   depresses tool-selection precision.

## Interpretation & next steps

The harness, adapter, and safety envelope are validated end-to-end against a
real model. The 4-bit 7B candidate is close on latency but not yet trustworthy
on schema reliability (0.875) or the "refuse to invent facts" axis. Options for
a future pinning task (out of scope for P4-006's harness deliverable):

- Evaluate the larger `Qwen2.5-14B-Instruct-4bit` and `Ministral-8B` candidates
  (already listed in `scripts/benchmark-mlx.sh`).
- Strengthen the anti-fabrication prompt for the `etymology` action and/or gate
  the etymology action to require a successful `lookup_etymology` result.
- Compare 8-bit only if 4-bit factuality remains insufficient after prompt work.

No model is pinned in configuration yet; the tutor remains optional and the core
study flow is unaffected (P4-005). Re-run with `./scripts/benchmark-mlx.sh`.
