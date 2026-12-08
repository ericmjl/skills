# Research code flag catalog

Evidence-based flags for the three review lenses in `SKILL.md`. Apply rules
contextually: a pattern is not a finding when surrounding code already
controls the risk, or the behavior is documented and appropriate.

## Fix owner values

- `agent`: the intended behavior is already established by the code or its
  documentation, so the agent can implement the fix after normal Phase 2
  approval. Careful validation is still part of the job.
- `conditional`: one specific fact or researcher decision is needed before
  editing. The finding should either recommend one evidence-backed choice
  for explicit approval, or ask the precise question.
- `researcher`: code and data alone cannot determine the correct research
  or privacy decision. Report it; the agent may still implement an exact
  decision after the responsible researcher provides one.

Data availability can make a `conditional` fix safe to implement, but it
never turns a `researcher` row into an `agent` row.

When one root cause matches several IDs, report one finding under the most
specific ID and name the related IDs in parentheses.

## Privacy and secrets

| ID | Detect | Severity guidance | Fix owner |
|---|---|---|---|
| P-1 | Credentials, tokens, passwords, private keys, or connection strings in code or config | Critical | researcher |
| P-2 | The package appears to contain real confidential data despite the gate confirmation | Critical when evidenced; stop inspecting, do not expose values | researcher |
| P-3 | Direct or indirect identifiers retained in an output meant to be shared or published | Critical when confirmed, else High | researcher |

## Reproducibility and stability

| ID | Detect | Severity guidance | Fix owner |
|---|---|---|---|
| R-1 | Sampling, assignment, simulation, imputation, or randomized algorithms lack controlled randomness | High | conditional |
| R-2 | An order-dependent operation lacks a complete deterministic sort | High when results may change | conditional |
| R-3 | Ties in ranking, sampling, deduplication, or assignment resolve inconsistently | High | conditional |
| R-4 | Behavior depends on current date, time, locale, time zone, or encoding without a parameter | Medium | conditional |
| R-5 | Required runtime or dependency versions undeclared | Medium | agent |
| R-6 | Mutable remote data or code downloaded without version, date, or integrity check | High | conditional |
| R-7 | User-specific paths or launch-directory dependence reduce portability | Medium | agent |
| R-8 | Interactive input or manual steps required mid-run | Medium | agent |
| R-9 | Rerunning creates duplicate results or changes the outcome | High | agent |
| R-10 | Raw source data overwritten or modified in place | Critical when destructive, else High | agent |
| R-11 | Fixed temp filename can collide with real intermediates | Medium when realistic, else Low | agent |
| R-12 | Cleanup may delete files outside the intended output folder | Critical when destructive, else High | agent |
| R-13 | Workflow can report success after a required step failed or a declared output is missing | High when results can be silently incomplete | agent |
| R-14 | A failed run can leave an incomplete output that looks final | High | agent |
| R-15 | Output row or column order can change between runs | Medium | agent |
| R-16 | Code relies on a stated condition (unique IDs, expected counts, valid ranges) but never checks it | Medium; High when violation changes results | agent |

Static inspection cannot establish identical outputs across clean runs.
Report that limitation even when no R-flag fires.

## Data integrity

| ID | Detect | Severity guidance | Fix owner |
|---|---|---|---|
| D-1 | Expected unique ID or key combination absent, unclear, or never validated | Medium; High if a consequential step relies on it | conditional |
| D-2 | Duplicates removed by input order or forced drop without stable logic | High | conditional |
| D-3 | Join cardinality undocumented or unchecked (unmatched rows unexamined) | Medium | conditional |
| D-4 | Many-to-many join explicit or confirmed | High; Critical if results may be corrupted | conditional |
| D-5 | Observations dropped without justification, counts, or identity inspection | High | researcher |
| D-6 | Appended inputs may have incompatible names, types, units, or schemas | High | conditional |
| D-7 | Type coercion can silently change identifiers, dates, categories, or precision | High when values may change | conditional |
| D-8 | Required columns, types, ranges, or nonmissing keys assumed but unvalidated | Medium | conditional |

## Variables, analysis, outputs

| ID | Detect | Severity guidance | Fix owner |
|---|---|---|---|
| V-1 | Constructed variable does not clearly match its documented definition | High when mismatch evident, else a question | researcher |
| V-2 | Transformations, normalization, units, or denominators undocumented or unchecked | Medium; High when likely incorrect | conditional |
| V-3 | Aggregation uses incomplete grouping keys or ambiguous missing handling | High | conditional |
| V-4 | Winsorization or outlier handling lacks documented cutoffs or justification | High when results affected | researcher |
| V-5 | Sampling, exclusion, imputation, or model-choice decisions hard-coded without explanation | High | researcher |
| V-6 | A categorical variable treated as continuous without evidence of intent | High when interpretation changes | researcher |
| V-7 | Function or method inconsistent with the documented estimand or design | High only with concrete evidence, else a question | researcher |
| O-1 | Final tables, figures, or datasets need manual copying or undocumented formatting | Medium | conditional |
| O-2 | Outputs not mapped to the scripts that produce them | Medium | agent |
| O-3 | Shared results not cross-checked for consistent totals, samples, or key statistics | Medium; High when inconsistencies visible | conditional |

## Package structure (whole-package reviews only)

| ID | Detect | Severity guidance | Fix owner |
|---|---|---|---|
| K-1 | No single documented entry point for the workflow | Medium | conditional |
| K-2 | README missing software, versions, runtime, entry point, config, outputs | Medium | agent |
| K-3 | Mapping from inputs to scripts to outputs unclear | Medium | agent |
| K-4 | One script depends on state left in memory by another | High | agent |
| K-5 | Core parameters or research choices must be edited in several places | Medium | agent |

Do not require a README or entry point when the review covers one or two
standalone scripts.

## Sources

Categories and severity practice adapted from public research-standards
work: World Bank DIME coding standards checklists and reproducibility
standards (https://github.com/worldbank/dime-standards), via the
`dime-worldbank/coding-agents-hub` review-skill workflow. Paraphrased; see
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
