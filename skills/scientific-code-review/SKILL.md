---
name: scientific-code-review
description: >-
  Review research code (analysis scripts, simulations, data pipelines,
  notebooks) for scientific correctness, reproducibility, and data integrity
  — what a software review does not check. Runs a privacy gate before
  reading files, reviews through three lenses (reproducibility and stability,
  data integrity, method fidelity: units, keys, statistical specifications),
  and separates findings the agent may fix from research decisions that
  belong to the researcher (sampling, imputation, winsorization, variable
  definitions, model choice). Optional deep modules: map a paper's empirical
  claims to the code, and verify derivations and numerical stability. Use
  when reviewing a pull request or changes to scientific, statistical, or
  data-analysis code in Python, R, Stata, Julia, or MATLAB, when asked
  whether results can be reproduced, or when checking that code implements
  the method a paper describes. For general software conventions and spec
  review, use pr-review.
license: MIT
metadata:
  created_at: "2026-12-07"
---

# Scientific code review

Review research code for what a software review cannot see: whether the
results are right, whether a stranger could rerun them, and whether the code
implements the method the paper or plan describes.

The skill keeps two questions separate that normal reviews blend: which
defects the agent may fix, and which decisions belong to the responsible
researcher.

## Usage

Use this skill when the review target is scientific or analysis code:
estimation scripts, cleaning pipelines, simulation or numerical code,
sampling or treatment-assignment code, analysis notebooks.

Inputs to accept:

- A PR number, URL, or branch (review with `gh`), or a local folder or file
  list (review in place)
- Optional: the method description (paper, preregistration, analysis plan,
  README). Without one, method questions stay questions, not findings.
- Optional: the paper or manuscript, for claim-to-code mapping
- Optional: the review scope (whole package, one script, one PR's diff)

Load references when the matching step runs, not all at once:

- Stage 2 lenses: [references/flag-catalog.md](references/flag-catalog.md)
- A paper or manuscript is in scope:
  [references/paper-code-alignment.md](references/paper-code-alignment.md)
- Numerical kernels, simulations, or statistical routines are in scope:
  [references/numerical-checks.md](references/numerical-checks.md)

## Requirements

- `gh` authenticated for PR reviews; otherwise a local checkout or folder
- A method description for method-fidelity checks (see Usage)
- Read access to the code. Do not request access to the data; see the
  privacy gate in Stage 0.

## What It Does

A read-only review in three lenses, then an optional fix phase:

0. Privacy gate before reading any file, including filenames
1. Scope and context: entry point, languages, method description, data map
2. Three lenses: reproducibility and stability, data integrity, method
   fidelity
3. Evidence rules: observed defects versus unverified concerns, verbatim
   anchors, honest limits of static inspection
4. A report whose findings each carry a severity and a fix owner
5. Optional Phase 2: implement only approved fixes; research decisions stay
   with the researcher

## How It Works

### Stage 0: privacy gate

Before listing or reading any file — code, documentation, configuration, or
data — ask the user to confirm the review folder holds no private,
confidential, restricted, or personally identifying data. Offer a code-only
review with data files moved out if they are unsure.

Treat only an unambiguous yes as consent. Treat "probably fine",
"should be okay", or silence the same as a no: do not proceed, and repeat
the offer to move data files out.

Consent to inspect is not consent to execute or modify. Phase 1 never runs
project code and never opens data files.

### Stage 1: scope and context

Inventory what is in scope without opening data:

- Languages, entry-point script or master script, dependency files, tests,
  declared outputs
- The method description: paper, preregistration, analysis plan, README, or
  codebook. Record what exists. Missing method documentation is itself a
  finding (the reviewer cannot check intent without it).
- Whether this is a whole-package review or a diff review, and say which

If the user gave no scope, state the inferred scope and continue; do not
stop to ask unless the privacy gate failed.

### Stage 2: review lenses

Apply [references/flag-catalog.md](references/flag-catalog.md) in this
order. A pattern is not a finding when code elsewhere already controls the
risk. Do not turn stylistic preferences into findings.

**Lens 1 — reproducibility and stability.** Could a stranger rerun this and
get the same numbers? Uncontrolled randomness, order-dependent operations,
unpinned dependencies, mutable remote data, raw data written in place,
reruns that change results, silent partial failures. Also: seeds, sorting
before order-sensitive steps, versions, paths, and idempotent outputs.

**Lens 2 — data integrity.** Could rows be silently lost, duplicated, or
misjoined? Key uniqueness never asserted, join cardinality unchecked,
deduplication by input order, silent type coercion of identifiers or dates,
conflated missing-value codes, appends of incompatible schemas.

**Lens 3 — method fidelity.** Does the code do what the method says?
Constructed variables that differ from their documented definitions, units
or denominators left implicit, sampling or exclusion rules that differ from
the stated design, statistical specifications inconsistent with the stated
estimand. Trace the scientific assumptions through the actual code:
coordinate systems, strand or frame where relevant, identifiers, units.

Check for stale review artifacts (old `*_review*.md` reports, past agent
output) and ignore their conclusions. Review the code as it stands.

When a paper or manuscript is part of the review, also run
[references/paper-code-alignment.md](references/paper-code-alignment.md).

When the scope includes numerical kernels, simulations, optimization, or
statistical routines, also run
[references/numerical-checks.md](references/numerical-checks.md).

### Stage 3: evidence rules

These rules bound every finding:

- Separate **observed defects** (you can quote the code that shows the risk)
  from **unverified concerns** (the risk depends on data, runtime, or
  research intent you cannot see). Label them differently.
- Every finding carries a verbatim anchor: file, line, and the exact source
  text. If you cannot anchor it, it is a question, not a finding.
- Static inspection cannot prove outputs match across runs, that a join is
  correct on the real data, or that an estimator matches the estimand. State
  these limits in a Limitations section rather than implying you checked.
- Severity comes from consequence and evidence, not from how hard the fix
  is. Repeating a style problem many times does not raise its severity.
- Tests that restate the implementation are weak evidence of scientific
  correctness. A test asserting only that an output file exists proves
  nothing about the numbers in it.
- A missing condition check counts as a finding only when the condition is
  stated or clearly required somewhere in the package; otherwise report it
  as a question.

### Stage 4: report

One finding per row. Fields:

- `id`: the flag ID from the catalog, or `Q` for a question
- `severity`: `critical` (privacy exposure, destructive behavior, materially
  wrong results), `high` (strong risk of wrong results or unreproducible
  workflow), `medium` (fragility, missing validation, portability),
  `low` (readability or consistency)
- `anchor`: `path:line` plus the verbatim source text
- `finding`: what is wrong and the realistic trigger
- `fix owner`: `agent` (straightforward, intent already established),
  `conditional` (one specific researcher decision or fact needed first), or
  `researcher` (a research or privacy decision; report only)
- `suggested fix`: for `agent` and `conditional` rows; for `conditional`
  rows, state the exact question or the one evidence-backed proposal

End with a Limitations section: what static inspection could not establish.
Do not add a numeric quality score or a grade the evidence does not support.
Zero findings is a valid result; do not invent one.

### Stage 5: optional fixes (Phase 2)

Only enter Phase 2 when the user asks for changes.

1. Ask whether the project is tracked with Git, and if so make changes on a
   new branch so the user can review the complete diff. Do not initialize a
   repository or create a branch unless the user asks for that.
2. Implement only approved findings. A blanket "do the straightforward
   ones" covers `agent` rows only. Approving one named `conditional`
   proposal establishes the intent it stated; the researcher still owns
   every other `conditional` and `researcher` row.
3. Sampling rules, treatment assignment, observation exclusions, imputation,
   winsorization, variable definitions, and statistical specifications
   always require the researcher's decision. Never pick a side silently.
4. Validate in proportion to risk. Running the one affected script to
   confirm a fix is allowed in Phase 2 with the user's approval; running the
   full pipeline is not, unless the user asks.
5. Report changed files, verification performed, remaining limitations, and
   findings left for the researcher.

## Related skills

- `pr-review` — conventions, spec fidelity, and security for the software
  side of a PR. Use both when a research PR also ships package, test, or
  infrastructure code.
- `prove-work-done` — when someone claims the results reproduce or the fix
  works; that skill gathers the evidence, this one judges the code.
- `pre-submission-reviewer` — reviews the manuscript, not the code behind it.
- `audit-before-rewrite` — before applying a large suggested rewrite to
  analysis code, so no research decision encoded in the old code is dropped.
