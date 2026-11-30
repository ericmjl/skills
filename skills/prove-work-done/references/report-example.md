# Report example

A filled-in report for a fictional PR. Notes in italics name the part of
Step 5 that each block shows. All names, numbers, and URLs are invented.

**The PR:** #48, "Guests can no longer export the contact list". It closes
issue #41, whose done-when list has two items: an anonymous export is
rejected, and a guest no longer sees the Export button.

---

*The verdict comes first (Step 5.1).*

**Proven on head `4c1f0a2`. Ready to merge.** Two claims are proven on the
PR's preview deployment. One is left for the production check after the merge.

## What was proven

*One block per claim, with a before/after table and the literal output
(Step 5.2).*

**Claim 1 — an anonymous export is rejected.** I sent the same three requests
to production, which runs `main`, and to the preview for PR #48.

| Request to `GET /api/contacts/export` | `main` (live)      | PR #48 (preview)                      |
| ------------------------------------- | ------------------ | ------------------------------------- |
| No session cookie                     | `200`, 18,204 rows | `401` `{"error":"Sign in required"}`  |
| An expired session cookie             | `200`, 18,204 rows | `401` `{"error":"Sign in required"}`  |
| A signed-in owner (positive control)  | `200`, 18,204 rows | `200`, 18,204 rows                    |

The last row is the positive control. It shows that the preview still serves
owners, and that its row count matches production, so the preview is not an
empty database that rejects everything.

**Claim 2 — a guest no longer sees the Export button.** I opened the contacts
page at 1280×800, signed out, on both versions.

![Before: on main, a guest sees an Export button](before.png)

*Caption: on `main`, a guest sees the Export button.*

![After: on PR #48, a guest sees no Export button](after.png)

*Caption: on PR #48, the Export button is gone for a guest.*

| Signed-out page | `main`                 | PR #48                 |
| --------------- | ---------------------- | ---------------------- |
| Buttons         | `Sign in`, `Export`    | `Sign in`              |

**Tests.** CI on `4c1f0a2` passed `typecheck` and `test`. The three new tests
in `canExport.test.ts` fail on the version of `canExport.ts` that `main` has,
with `expected false to be true`. Each mutation that I tried (drop the owner
check, drop the session check) turned exactly one of them red.

## What the proof found

*Bugs and surprises, even ones outside the PR (Step 5.3).*

The "expired session cookie" row was not in the claim list. I added it after I
saw that `main` accepts a session cookie for 30 days after the password
changes. That is a separate bug, now issue #52. It is outside this PR.

## Not proven

*Required. Each item says why, and where it can be proven (Step 5.4).*

- **A token that expires at the sign-in provider.** The preview has no real
  sign-in provider, and I found no way to run that path before the merge.
  Check it on production after the merge: sign in, let the provider token
  expire, and reload the page. The page should ask for the password again.

## Cleanup

*What was stopped and removed, and the state of the tree (Step 5.5).*

Both local servers are stopped. The base worktree is removed. The probe output
is deleted. `git status` prints nothing.

## Where it stands

*The PR, its SHA, its checks, and a way for the reviewer to check it
themselves (Step 5.6).*

PR #48 is open and `MERGEABLE`, with every check green on `4c1f0a2`. To see it
yourself, open the preview as a guest and then as an owner:
`https://preview.example.com/pr-48/contacts`

Say the word, and I will post this report as a comment on #48.
