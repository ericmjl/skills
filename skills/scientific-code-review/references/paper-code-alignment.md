# Paper-to-code alignment

Run this module when a paper or manuscript is part of the review. Goal:
check that the code implements the paper's main empirical claims, and flag
where the two point in different directions.

Treat gaps as items to verify, not accusations. Be conservative: mark a
match HIGH only when the specification, variable mapping, or output is
genuinely clear.

## Step 1: extract the claim inventory

Read the paper (main text, methods, and main tables; skip appendices unless
a claim points there). Record only what is likely to map to code:

- Research question or hypothesis
- Sample description and restrictions, time period
- Data sources
- Dependent variables and key explanatory variables or treatments
- Estimation methods; fixed effects and clustering where stated
- Main tables and figures (titles and what each claims)
- Headline quantitative claims (directions and magnitudes)

Store this as the claim inventory. Do not try to extract every statistic.

## Step 2: map each claim to code

For each inventory item, search the code for the implementation and assign
a confidence label:

- `HIGH`: clear, specific match (the spec, output, or variable mapping is
  unambiguous)
- `MEDIUM`: plausible match, not airtight
- `LOW`: weak or indirect match
- `NOT FOUND`: no plausible match in the reviewed files

Record as: paper element -> code evidence (file:line) -> label -> note.

## Step 3: report

Emit exactly these sections:

- **Verified matches**: the `HIGH` (and strong `MEDIUM`) items, up to ten.
- **Items to verify**: `LOW` and `NOT FOUND` items, up to twelve, each with
  why it deserves a check.
- **Likely discrepancies**: only where paper and code point in different
  directions — different sample restrictions, a control set that differs,
  a clustering level that differs, numbers that cannot come from the
  shipped code. Each discrepancy is a `V-7` finding in the main report,
  severity per the catalog.
- **Coverage notes**: what was easy to match, what was ambiguous, what may
  live outside the reviewed files.

## Rules

- Ignore stale review artifacts (old review reports, past agent output)
  while mapping. Map the code as it stands.
- Confine code reading to the reviewed files and the files they reference;
  say when a claim may live in an unreviewed file.
- A discrepancy between paper and code is evidence, not a verdict: the
  paper may describe a later version, or the repo may hold an earlier one.
  Check commit dates and versions before calling something a discrepancy.
