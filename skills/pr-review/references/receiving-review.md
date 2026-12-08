# Receiving review feedback

The full pattern for working reviewer comments on a PR you own. Verify
before implementing; technical correctness over social comfort.

## The response pattern

1. READ: all comments, without reacting
2. UNDERSTAND: restate each requirement in your own words, or ask
3. VERIFY: check each comment against the codebase
4. EVALUATE: is it technically sound for THIS codebase?
5. RESPOND: fix, or push back with reasoning
6. IMPLEMENT: one item at a time, testing each

## Clarify before implementing

If any item is unclear, stop and ask about it before implementing any item.
Items may be related; partial understanding produces wrong fixes.

```text
Reviewer: "Address comments 1-6"
You understand 1, 2, 3, 6; 4 and 5 are ambiguous.

Wrong:  fix 1, 2, 3, 6 now, ask about 4, 5 later
Right:  "1, 2, 3, 6 are clear. Before I start: on 4, do you mean X or Y?
        On 5, should the check live at ingestion or at use?"
```

## Verify each comment first

Before implementing a suggestion, check:

- Technically correct for this codebase and its versions and platforms?
- Does it break existing behavior or a documented decision?
- Is there a reason the current code does it this way (search history,
  comments, tests before concluding)?
- Does the codebase already have the helper the suggestion asks you to
  write or import?
- Is the suggested feature used anywhere? If not, propose removing the
  dead path instead of building it out (YAGNI).

If you cannot verify the claim, say so and ask:
"I can't reproduce the failure you describe on the head SHA — can you share
the input or log?"

## Implementation order

1. Blocking issues: anything that breaks, corrupts data, or is a security
   hole
2. Simple fixes: typos, imports, renames
3. Complex fixes: refactors, logic changes

Test each fix individually. Then confirm no regressions.

## When to push back

Push back when the suggestion breaks existing functionality, the reviewer
lacks context, it violates YAGNI, it is technically incorrect for this
stack, or it conflicts with an earlier decision the user made. How:

- Technical reasoning, not defensiveness
- Name what you checked (file, test, command) so the reviewer can re-check
- Reference working tests or code that prove the current behavior
- If it is architectural and the user decided it, say that and ask them to
  weigh in

If you pushed back and the reviewer was right:

- "You were right — I checked X and it does Y. Implementing now."
- No long apology, no defending the pushback.

## Replies

- Reply in the comment thread (`POST /repos/{owner}/{repo}/pulls/{n}/comments/{id}/replies`),
  not as a top-level comment.
- No performative agreement: "You're absolutely right!", "Great point!",
  "Thanks for catching that!" are all banned. State the fix instead:

```text
Wrong: "Great catch! Removing the legacy path now."
Right: "Fixed — the legacy path is gone (`src/legacy.ts` deleted); the only
       remaining caller was the one you flagged."
```

- When declining a suggestion, the reply names the check that justifies
  declining:

```text
"Keeping this as-is: `grep -r formatLegacyDate` shows no callers, so
building the config knob would add an unused surface. Happy to revisit
when a caller appears."
```

## Red flags

- Implementing suggestions batch, untested
- "You're absolutely right!" as an opening
- Silent agreement followed by no change
- Deleting review threads to make comments disappear
- Arguing past the second round without new evidence — escalate to the user
