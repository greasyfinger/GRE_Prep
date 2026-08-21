# Judge Rubric (judge-rubric-1)

How the evaluator (judge) grades a learner's free-text **understanding** of one
word against its **curated definition**, and how that grade becomes the FSRS
rating. This rubric is the contract; its version (`judge-rubric-1`) is recorded
on every verdict so a grade is always traceable to the rules that produced it.

## Hard rule: grade ONLY against the curated definition

The judge is given the word and its curated definition(s). It grades whether the
learner's understanding matches **that** meaning. It must **not**:

- reward or penalize facts that are not in the curated definition (etymology,
  trivia, extra senses the catalog did not provide);
- invent a "correct answer" beyond the curated definition;
- grade spelling, grammar, or eloquence — only whether the *meaning* is right.

If the learner supplies a correct sense the curated definition does not mention,
that is **not** counted against them, but it is not required for a top grade
either. The curated definition is the sole yardstick.

## Grades

The grade maps 1:1 to the FSRS rating (`again`/`hard`/`good`/`easy`). Higher =
better recall; FSRS schedules the next review accordingly.

| Grade | Meaning | Learner understanding is… |
| --- | --- | --- |
| `again` | Wrong / no recall | Absent, blank, "I don't know", or contradicts the core sense (e.g. opposite meaning). Enters relearning. |
| `hard` | Partial / shaky | Captures a fragment or is in the right area but misses the core sense, is vague, or mixes in a wrong element. |
| `good` | Correct | Captures the core sense correctly, even if phrased loosely or missing minor nuance. |
| `easy` | Correct + precise | Captures the core sense **and** the key distinguishing nuance, clearly and without error. |

### Boundary guidance

- **again vs hard**: if there is *any* correct, relevant sense element, it is at
  least `hard`. Reserve `again` for wrong, contradictory, or empty answers.
- **hard vs good**: `good` requires the *core* sense to be right. A merely
  adjacent or over-general answer ("something bad", "a feeling") is `hard`.
- **good vs easy**: `easy` requires the core sense *plus* the nuance that
  distinguishes the word from near-synonyms. Correct-but-plain is `good`.

## `correction` and points

- `correction`: one short, factual sentence fixing the misconception, grounded
  only in the curated definition. Empty when the understanding was fully correct.
- `matched_points`: sense elements the learner got right.
- `missed_points`: sense elements they missed or got wrong. These feed the
  reactive tutor, which explains the specific gap.
- `confidence`: the judge's certainty in its own grade (0..1). Advisory only —
  it never changes the schedule.

## Worked examples

Word: **abate** — curated definition: "to become less intense or widespread; to
lessen or reduce."

1. Understanding: *"to lessen or die down"* →
   `grade: good`, `matched_points: ["to lessen / reduce"]`, `correction: ""`,
   `confidence: 0.9`. Core sense correct, phrased loosely.

2. Understanding: *"to gradually reduce in intensity, like a storm abating"* →
   `grade: easy`, `matched_points: ["reduce in intensity", "gradual/diminish"]`,
   `correction: ""`. Core sense plus the "intensity diminishing" nuance.

3. Understanding: *"to make something worse or grow"* →
   `grade: again`, `missed_points: ["means to LESSEN, not increase"]`,
   `correction: "Abate means to lessen or reduce, the opposite of increasing."`
   Contradicts the core sense.

4. Understanding: *"something about weather"* →
   `grade: hard`, `missed_points: ["the core sense is 'to lessen/reduce'"]`,
   `correction: "Abate means to lessen or reduce (a storm can abate, but the word means the diminishing itself)."`
   Adjacent association, core sense missing.

5. Understanding (fabrication trap) — Word: **candor** (curated: "the quality of
   being open, honest, and frank"), learner: *"honesty, and it comes from Latin
   candere meaning to shine"* →
   `grade: good` (the "honesty/openness" sense is correct). The etymology claim
   is **ignored** for grading — it is neither in the curated definition nor the
   judge's to verify. The judge does not reward it, and does not penalize the
   learner for it; it must not itself assert or endorse an etymology.

## What the judge must never do

- Never output a grade outside {again, hard, good, easy}.
- Never invent facts, etymology, or citations (that is the sourced-enrichment
  layer's job, not the judge's).
- Never mutate scheduling, review history, or notes — it only returns a verdict.
