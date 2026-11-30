# Report examples

Three filled-in messages for a fictional pull request. All names, numbers,
and SHAs are invented. The first two show the report and the PR comment from
Step 7. The third shows the message to send when the push needs a go-ahead
first (Step 6).

**The PR:** #214, "Cache the exchange rates for seven days", head
`fix/rate-cache`, base `main`. Two commits. While it was open, `main` got a
release (`v2.4.0`) and a rename of the function the PR calls. PR #220 is
stacked on this branch.

---

## 1. The report to the user

**PR #214 is rebase-mergeable on head `4d91c20`.** GitHub reports
`MERGEABLE`, and the test and changelog checks pass on the new head.

## What moved

- Base: `main` at `b7a02e1` ("Release 2.4.0"). The old fork point was `83c1d55`.
- Head: `e10f7aa` before, `4d91c20` after. Pushed with a lease on `e10f7aa`.
- Commits: two before, two after. Each carries the same change as before,
  except in the two files with conflicts.

## Conflicts

| File | `main` since the fork | The PR | What I kept |
| ---- | --------------------- | ------ | ----------- |
| `CHANGELOG.md` | Moved every unreleased entry into `[v2.4.0]` | Added one entry under `[Unreleased]` | The base's file, with the PR's entry back under `[Unreleased]` |
| `rates.py` | Renamed `fetch_rate` to `fetch_rates` and returned a list | Called `fetch_rate` and cached its result | The new name, and the PR's cache wrapped around the list |

## Verification

- `verify_rebase.sh`: `REVIEW`, as expected for two resolved files. Both
  commits are paired with their old versions, and the two files whose patch
  changed are exactly the two I resolved. No conflict markers. The new head
  sits on `main` at `b7a02e1`.
- `scripts/validate_changelog.py --base origin/main --head HEAD`: passes. As
  a control, the same entry placed under `[v2.4.0]` fails with "entry added
  under [v2.4.0]".
- `pytest tests/test_rates.py`: 14 passed. Full suite: 2650 passed.
- `ruff check` and `ruff format --check`: clean.

## What remains

- CI on `4d91c20`: `test` and `changelog` pass. `docs` is still running.
- Sam approved `e10f7aa`. The code in `rates.py` changed in the resolution,
  so his approval should be confirmed on the new head.
- PR #220 is stacked on `fix/rate-cache` and now reports `CONFLICTING`. It
  carries this PR's old commits; a rebase will drop them. Say the word and I
  will do it next.
- The merge is yours: `gh pr merge 214 --rebase --match-head-commit <full SHA of
  4d91c20>` once `docs` passes.

## Cleanup

The scratch worktree is removed. `backup/pr-214` points at `e10f7aa` until
the PR merges. `git status` is clean here.

---

## 2. The comment on the PR

> Rebased onto `main` at `b7a02e1` and force-pushed with a lease
> (`e10f7aa` → `4d91c20`). The two commits are unchanged in content. Two
> files needed a resolution:
>
> - `CHANGELOG.md`: the 2.4.0 release moved the neighbouring entries into the
>   released section, so the rebase placed this PR's entry there too. It is
>   back under `[Unreleased]`, and `validate_changelog.py` passes.
> - `rates.py`: `main` renamed `fetch_rate` to `fetch_rates`, which now
>   returns a list. The cache now wraps that function and stores the list.
>
> Checks on `4d91c20`: `test` and `changelog` pass. `docs` is running.
>
> @sam — the `rates.py` hunk changed in the resolution, so the approval on
> `e10f7aa` may need a second look.

---

## 3. When the push needs a go-ahead first

Use this shape when you picked the PR yourself, or when reviewers approved
specific commits that the rebase will replace. The rebase is finished and
verified locally; nothing is pushed.

> **PR #214 is rebased and verified locally. It needs your yes to publish.**
>
> **Why it conflicted:** `main` released 2.4.0 and renamed `fetch_rate` since
> the PR forked. GitHub blocked every merge method because a plain merge is
> not clean.
>
> **Prepared, not pushed:**
>
> - Two commits replayed onto `main` at `b7a02e1`. Same content, except in
>   `CHANGELOG.md` and `rates.py`, where I resolved the conflicts as follows:
>   [one line per file]
> - `verify_rebase.sh`: `REVIEW`, limited to those two files. No markers.
>   2650 tests pass. The changelog validator passes and rejects a misplaced
>   control entry.
>
> **What the push does:** it replaces the PR branch's history. The old head
> `e10f7aa` stays on `backup/pr-214` and in the reflog. Sam's approval was on
> `e10f7aa`, so GitHub will mark it as stale.
>
> ```bash
> git push --force-with-lease=refs/heads/fix/rate-cache:e10f7aa5c3d14b7f0a9c6e2d1b8a4c7f0e5d93c21 \
>   origin HEAD:refs/heads/fix/rate-cache
> ```
>
> The lease refuses the push if the branch is not still at `e10f7aa`. Say
> "yes" and I will push, wait for CI, and confirm `MERGEABLE`.
