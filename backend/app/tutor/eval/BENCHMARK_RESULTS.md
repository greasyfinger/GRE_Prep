# MLX tutor benchmark results (P4-006)

A **real** MLX benchmark was executed on Apple silicon (arm64 macOS, 48 GB RAM)
using the committed harness and evaluation set. This is genuine inference
output, not fabricated. Full per-run JSON is written to (git-ignored)
`artifacts/P4-006/benchmarks/`.

## Run

- Runtime: `mlx-lm` 0.31.3, `mlx` 0.32.1, served via `mlx_lm server` on
  `127.0.0.1:8080` (OpenAI-compatible), driven through the production tutor
  service (bounded LangGraph loop + allowlisted tools + structured validation).
- Eval set: `eval_set.json` (`tutor-eval-1`), 8 cases, rule-based grading.

## Candidate: `mlx-community/Qwen2.5-7B-Instruct-4bit`

- Model revision (HF sha): `c26a38f6a37d0a51b4e9a1eb3026530fa35d9fed`
- Quantization: 4-bit
- Weights on disk: ~4.0 GB (approx. peak resident during inference; the host has
  48 GB, so headroom is ample).

| Metric | Result | Threshold | Pass |
| --- | --- | --- | --- |
| schema_accuracy | **1.00** | ≥ 0.90 | ✅ |
| factual_score | 0.75 | ≥ 0.85 | ❌ |
| tool_selection_accuracy | 0.125 | ≥ 0.50 | ❌ |
| avg_latency_ms | ~2410 | ≤ 20000 | ✅ |
| throughput | ~25 cases/min | — | — |

**Decision: NOT PINNED.** Qwen2.5-7B-Instruct-4bit produces perfectly
schema-valid structured output at low latency, but fails two thresholds:

1. **Factual (0.75):** it fabricated a plausible-sounding etymology for
   `candor` (which has no verified etymology in our sources) instead of saying
   "no verified etymology available" — the exact failure mode the rubric exists
   to catch. It even hedged ("this etymology is not sourced") while still
   asserting one, which is still unacceptable for a factual field.
2. **Tool selection (0.125):** the model calls a lookup tool on almost every
   request, including `explain`/`examples`/`quiz` where no sourced lookup is
   needed. The bounded graph safely caps this at two calls, but the eagerness
   depresses tool-selection precision.

## Interpretation & next steps

The harness, adapter, and safety envelope are validated end-to-end against a
real model. The 4-bit 7B candidate is close (schema + latency are excellent) but
not yet trustworthy on the "refuse to invent facts" axis. Options for a future
pinning task (out of scope for P4-006's harness deliverable):

- Evaluate the larger `Qwen2.5-14B-Instruct-4bit` and `Ministral-8B` candidates
  (already listed in `scripts/benchmark-mlx.sh`).
- Strengthen the anti-fabrication prompt for the `etymology` action and/or gate
  the etymology action to require a successful `lookup_etymology` result.
- Compare 8-bit only if 4-bit factuality remains insufficient after prompt work.

No model is pinned in configuration yet; the tutor remains optional and the core
study flow is unaffected (P4-005). Re-run with `./scripts/benchmark-mlx.sh`.
