# Third-party notices

Legal attribution. Do not load this file into a review prompt.

This skill paraphrases review-workflow ideas from the following sources. It
is not a fork and vendors no upstream source.

- `dime-worldbank/coding-agents-hub` (research-code-review skill): the
  privacy gate before inspection, the read-only phase, the fix-approval
  flow, and severity-by-consequence practice. That repo carries no license,
  so all ideas here are paraphrased from the skill and from the public
  World Bank DIME standards it cites
  (https://github.com/worldbank/dime-standards).
- `claesbackman/AI-research-feedback` (review-paper-code, MIT): the
  paper-to-code claim inventory and HIGH/MEDIUM/LOW/NOT FOUND confidence
  labels, and the rule to ignore stale review artifacts.
- `athola/claude-night-market` (math-review-playbook, MIT): derivation
  re-verification with a CAS, stability checks, the deviation-record
  format, and verbatim source anchors for findings.
- `ariert-Gur-lab/Academic-Research-Framework` (research-code-review,
  MIT per its frontmatter): the scientific-method description as a review
  input, and separating observed defects from unverified concerns.

## Studied upstream paths

- `coding-agents-hub`: `skills-library/ai-review-code/research-code-review/`
  (`SKILL.md`, `references/review-flags.md`, `references/languages.md`)
- `AI-research-feedback`: `Skills/review-paper-code/SKILL.md`
- `claude-night-market`: `plugins/pensive/skills/math-review-playbook/`
  (`SKILL.md`, `modules/derivation-verification.md`)
- `Academic-Research-Framework`: `.claude/skills/research-code-review/SKILL.md`
