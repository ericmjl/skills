# Recipes

Commands for each step of `resolve-pr-conflicts`. Every command here was run
on a scratch repository or on a live pull request. Replace the placeholders:

`<PR>` is the pull request number, `<base>` and `<head>` are branch names,
`OLD_HEAD` is the full SHA of the head before the rebase, `NEW_BASE` is the
SHA of the base tip you rebase onto, and `OLD_BASE` is
`git merge-base "$NEW_BASE" "$OLD_HEAD"`.

## Contents

1. Survey by hand
2. Prepare: scratch worktree, backup, undo
3. Rebase
4. Read a conflict
5. Resolution patterns
6. A clean auto-merge into the wrong place
7. Verify by hand
8. Push with a lease
9. Confirm on GitHub
10. Stacked PRs
11. When you cannot push
12. Abort and restore

## 1. Survey by hand

`scripts/pr_conflict_survey.sh` runs these commands. Use them alone when you
need one fact or when the script's answer surprises you.

```bash
git fetch origin "+refs/heads/<base>:refs/remotes/origin/<base>" "+refs/heads/<head>:refs/remotes/origin/<head>"
BASE_SHA="$(git rev-parse "origin/<base>")"
HEAD_SHA="$(git rev-parse "origin/<head>")"
MB="$(git merge-base "$BASE_SHA" "$HEAD_SHA")"
git rev-list --left-right --count "$BASE_SHA...$HEAD_SHA"   # behind, then ahead
git cherry "$BASE_SHA" "$HEAD_SHA"                          # '-' = already on base by content
comm -12 <(git diff --name-only "$MB" "$BASE_SHA" | sort) \
       <(git diff --name-only "$MB" "$HEAD_SHA" | sort)     # files both sides changed
git merge-tree --write-tree --name-only "$BASE_SHA" "$HEAD_SHA"; echo "exit=$?"
```

The last command is the test GitHub runs. It exits 0 for a clean merge and 1
for conflicts, and it prints the conflicted paths after the tree id. Check
`$?` directly, not through a pipe, because a pipe reports the last command's
status. It needs git 2.38 or newer. On older git, run
`git merge --no-commit --no-ff "origin/<base>"` in a scratch worktree, read
the result, and run `git merge --abort`.

GitHub's two fields answer different questions:

| Field | Value | Meaning |
| ----- | ----- | ------- |
| `mergeable` | `MERGEABLE` | A plain merge of the head into the base is clean |
| | `CONFLICTING` | That merge has conflicts. GitHub calls this `DIRTY` in the next field |
| | `UNKNOWN` | GitHub is still computing. Ask again in a few seconds |
| `mergeStateStatus` | `CLEAN` | Mergeable, and every required check and review is satisfied |
| | `UNSTABLE` | Mergeable. A check is pending, or a non-required check failed |
| | `BLOCKED` | Mergeable, but a required review or check is missing |
| | `BEHIND` | Mergeable, but the head is behind the base, and the base requires up-to-date branches |
| | `DRAFT`, `HAS_HOOKS` | Not a conflict. The PR is a draft, or a pre-receive hook will run |

## 2. Prepare: scratch worktree, backup, undo

```bash
OLD_HEAD="$(git ls-remote origin "refs/heads/<head>" | cut -f1)"
SCRATCH="$(mktemp -d)/pr-<PR>"
git worktree add --detach "$SCRATCH" "$OLD_HEAD"
git -C "$SCRATCH" switch -c "rebase-pr-<PR>"
git branch "backup/pr-<PR>" "$OLD_HEAD"
export GIT_EDITOR=true
```

`git ls-remote` reads the live tip. The local tracking ref can be stale, or
refreshed by an editor's background fetch, and both mislead a lease later.

- Undo a rebase in progress: `git rebase --abort`.
- Reset to the old head at any time before the push:
  `git reset --hard "backup/pr-<PR>"`.
- When finished: `git worktree remove --force "$SCRATCH"`. Keep the backup
  branch until the PR merges.

## 3. Rebase

```bash
git rebase "$NEW_BASE"
```

What git prints, and what it means:

- `Successfully rebased and updated ...`: done. Go to Step 5.
- `warning: skipped previously applied commit <sha>`: the base already has
  that commit's change, so git left it out. This is the stacked-PR case, and
  it is correct.
- `CONFLICT (content): Merge conflict in <file>` and
  `error: could not apply <sha>... <subject>`: git stopped at that commit.
  Go to Step 4.

A stacked PR whose parent was squash-merged needs the explicit form, because
the squash changed the parent's patch and git cannot recognize it:

```bash
# On the old head: the PR's own commits follow the parent's commits.
git log --oneline "$NEW_BASE"..HEAD
CUTOFF="$(git rev-parse <first-own-commit>^)"     # the parent branch's old tip
git rebase --onto "$NEW_BASE" "$CUTOFF"
```

`--onto` replays the commits after `CUTOFF` and nothing else.

When the dry run is clean and the PR is only behind, GitHub can do the rebase
on its servers:

```bash
gh pr update-branch <PR> --rebase
```

Then fetch the branch and run the verify script before you report. Without
`--rebase`, this command adds a merge commit to the PR branch. So does the
"Update branch" button.

## 4. Read a conflict

```bash
git status --short                       # the unmerged paths
git diff                                 # both sides, in one view
git show ":1:<file>"                     # the common ancestor
git show ":2:<file>"                     # ours
git show ":3:<file>"                     # theirs
git log --oneline "$MB".."$NEW_BASE" -- "<file>"   # what the base did to the file
```

| Status | Meaning |
| ------ | ------- |
| `UU` | Both sides changed the file |
| `AA` | Both sides added it |
| `DU` | Deleted on the base, changed in the PR |
| `UD` | Changed on the base, deleted in the PR |

Which side is which depends on the operation. This is the most common
mistake, so check it against the conflict labels: the label after
`<<<<<<<` names the side that is ours.

| Operation | `ours` (`:2`, `<<<<<<<`) | `theirs` (`:3`, `>>>>>>>`) |
| --------- | ------------------------ | -------------------------- |
| `git rebase` | The base, with the commits replayed so far | The PR commit being replayed |
| `git merge` | The branch you are on | The branch you merged in |

Start from one side when its file is the right base to edit:

```bash
git checkout --ours -- "<file>"     # during a rebase: the base's version
# re-apply the PR's change to that file, by hand
git add "<file>"
```

Then `git diff --cached "$NEW_BASE" -- "<file>"` shows what the PR will
change in that file. It should be the PR's change and nothing else.

## 5. Resolution patterns

Each pattern names the rule and the check.

**Changelog or release notes.** Rule: the base's file stays as it is, and
the PR's entry goes back under the unreleased heading, never under a version
that the base released since the fork. Check: the repository's changelog
validator, plus a negative control. Build the control as a commit object
that is on no branch, so the branch and the index are never touched:

```bash
BAD="$(git hash-object -w /tmp/changelog-with-a-misplaced-entry.md)"
IDX="$(mktemp)"
GIT_INDEX_FILE="$IDX" git read-tree HEAD
GIT_INDEX_FILE="$IDX" git update-index --cacheinfo "100644,$BAD,CHANGELOG.md"
TREE="$(GIT_INDEX_FILE="$IDX" git write-tree)"
rm -f "$IDX"
CTRL="$(git commit-tree "$TREE" -p HEAD -m "control: entry under a released version")"
<validator> --base "$NEW_BASE" --head "$CTRL"; echo "exit=$? (expect a failure)"
git status --short                                     # still clean
```

A validator that rejects the control and accepts your file is evidence. One
that accepts both checks nothing.

**A sorted list or registry**: contributors, imports, an index of pages,
a table sorted by key. Rule: keep both sides, in the file's order, with no
duplicates. Check: parse the file (`python3 -m json.tool`, a JSON or YAML
linter), and compare the entry count with the base's count plus the PR's
additions.

**A line that the PR's own commits rewrote more than once.** The conflict
stops the rebase once for each of those commits. Keeping both sides at every
stop stacks every old version of the line. Rule: at each stop, take the
incoming side's version of that line (it is the newest) and keep the base's
other lines. Check: count the lines that carry the PR's marker (its number,
say). The count on the new head must equal the count on the old head.

A lockfile is regenerated from the manifest, never merged by hand. Then run
the lock tool's own check. Flag names vary by version, so use the commands
that the repository's documentation or CI uses. Common forms:

| Lockfile | Regenerate | Check |
| -------- | ---------- | ----- |
| `pixi.lock` | `pixi lock` | `pixi lock --check` |
| `package-lock.json` | `npm install --package-lock-only` | `npm ci` |
| `pnpm-lock.yaml` | `pnpm install --lockfile-only` | `pnpm install --frozen-lockfile` |
| `uv.lock` | `uv lock` | `uv lock --check` |
| `poetry.lock` | `poetry lock` | `poetry check --lock` |
| `Cargo.lock` | `cargo update --workspace` | `cargo build --locked` |

**A generated file**: API types, a table of contents, a built artifact, a
rendered README. Rule: resolve its source, then regenerate it with the
repository's command. Check: run the generator twice. The second run changes
nothing.

**A rename on one side and an edit on the other.** Rule: the edit applies in
the renamed file, and the rename stays. Check:
`git log --follow --oneline -- "<new-path>"` shows the history through the
rename.

**A file added on both sides** (`AA`). Rule: both intents survive in one
file. Check: for each side, list what it added and confirm that each item is
in the result.

**A file deleted on one side and edited on the other** (`DU`, `UD`). Rule:
decide from evidence. Did the base replace the file with something else, or
does the PR still call it? Check: search for the file's name and its symbols
across the tree. Then record the decision with `git rm "<file>"` or
`git add "<file>"`.

**Code.** Rule: both changes hold. The base's rename, new signature, new
permission check, or new default applies to the PR's new code as well. Read
the base's commits on the file before choosing. Check: typecheck, the tests
for the changed files, and the full suite when the conflict touched
behavior. Then re-read the PR's diff and confirm that its own change is
still in it.

**CI workflow files.** Rule: the PR's job matches the base's current jobs.
Check: compare action versions, runner labels, and cache keys with the other
jobs in the same file.

After each file:

```bash
git add "<file>"
GIT_EDITOR=true git rebase --continue
```

## 6. A clean auto-merge into the wrong place

A rebase can finish without a stop and still be wrong. When bots move text on
the base, the PR's addition keeps its place beside its neighbor and lands in
a released section or an outdated list. After a clean rebase, read every file
that both sides changed:

```bash
comm -12 <(git diff --name-only "$OLD_BASE" "$OLD_HEAD" | sort) \
       <(git diff --name-only "$OLD_BASE" "$NEW_BASE" | sort)
git diff "$NEW_BASE" -- <those files>
```

When something is in the wrong place, fix it in a new commit on top, named
for what it does:

```bash
# edit the file
git commit -m "Move the changelog entry under [Unreleased]"
```

The verify script then lists one commit that exists only after the rebase.
Explain it in the report. To keep the PR's commit list exactly as it was,
put the fix in the commit that introduced it instead:

```bash
FIRST="$(git log --reverse --format=%H "$NEW_BASE"..HEAD -- CHANGELOG.md | head -1)"
# edit the file
git commit --fixup="$FIRST"
GIT_SEQUENCE_EDITOR=: git rebase -i --autosquash "$NEW_BASE"
```

Expect the same conflict at the fixup and again at every later commit that
edited the same lines. At each stop, take the entry as the incoming commit
words it (`git show "REBASE_HEAD:<file>"`), and place it in the unreleased
section with the file's spacing. The released section stays as the base has
it.

## 7. Verify by hand

`scripts/verify_rebase.sh` runs these checks. Run them alone when you want
the detail.

```bash
git merge-base --is-ancestor "$NEW_BASE" HEAD && echo "on top of the base"
git rev-list --count "HEAD..$NEW_BASE"              # must print 0
git rev-list --count --no-merges "$OLD_BASE..$OLD_HEAD"
git rev-list --count --no-merges "$NEW_BASE..HEAD"  # the same number
git range-diff "$OLD_BASE..$OLD_HEAD" "$NEW_BASE..HEAD"
git diff --stat "$OLD_HEAD" HEAD                    # empty = identical trees, a pure replay
diff <(git diff "$OLD_BASE" "$OLD_HEAD") <(git diff "$NEW_BASE" HEAD)
git grep -n -E '^(<<<<<<< |>>>>>>> )' HEAD -- <the PR's files>
```

`git range-diff` pairs each old commit with a new one. `=` means the same
patch. `!` means the pair differs, which is expected where you resolved a
conflict. `<` and `>` on separate lines mean no pair: a commit was dropped
or added. Read every `!`, `<`, and `>`.

The last diff compares the PR's change before with its change after. For a
pure replay it is empty. After real conflicts it lists the files you resolved
and nothing else.

## 8. Push with a lease

```bash
git push --force-with-lease="refs/heads/<head>:$OLD_HEAD" origin "HEAD:refs/heads/<head>"
```

The refspec on the right puts your local branch, whatever its name, on the
PR's branch. The lease on the left lets the push through only if the PR's
branch is still at `OLD_HEAD`.

- **Rejected with "stale info":** the branch moved since Step 1. Run
  `git fetch origin "<head>"`, read the new commits with
  `git log --oneline "$OLD_HEAD"..FETCH_HEAD`, and rebase onto the new tip
  with them included. Then verify and push again, with the lease on the new
  tip.
- **Undo after the push**, until the PR merges:

  ```bash
  CUR="$(git ls-remote origin "refs/heads/<head>" | cut -f1)"
  git push --force-with-lease="refs/heads/<head>:$CUR" origin "$OLD_HEAD:refs/heads/<head>"
  ```

- Never `--force`, and never a bare `--force-with-lease`. The bare form
  compares with the local tracking ref, which a background fetch can update
  without notice.
- Never push this way to the base branch.

## 9. Confirm on GitHub

```bash
for i in 1 2 3 4 5 6 7 8 9 10; do
  STATE="$(gh pr view <PR> --json mergeable,mergeStateStatus,headRefOid,commits \
    --jq '"\(.mergeable)/\(.mergeStateStatus) head=\(.headRefOid[0:8]) commits=\(.commits|length)"')"
  case "$STATE" in UNKNOWN*) sleep 5 ;; *) break ;; esac
done; echo "$STATE"
gh pr view <PR> --json headRefOid --jq .headRefOid     # must equal your new head
gh pr diff <PR> --name-only                            # the PR's own files
gh pr checks <PR> --watch --fail-fast                  # optional: wait for CI
```

`UNSTABLE` right after the push means that checks are running on the new
head. Wait for them, or report their state. `BLOCKED` means a required
review or check is missing. That belongs to the merge.

When other people wait on the PR, post the result as a comment:
[report-example.md](report-example.md) has a filled-in version.

## 10. Stacked PRs

A PR that targets this PR's branch carries this PR's commits under their old
SHAs. After your push, GitHub will report it as conflicting.

```bash
gh pr list --state open --base "<head>" --json number,title --jq '.[] | "#\(.number) \(.title)"'
```

Treat each one in turn, bottom-up: survey, rebase, verify, push with a
lease. When the parent has merged and GitHub moved the child's base to the
main branch, the child needs only a rebase: git drops the parent's commits.
When the parent's branch is about to be deleted, move every open child to
the main branch first with `gh pr edit <N> --base <main>`. A deleted base
branch can close the child instead, and a closed PR cannot be reopened
without that branch. `stacked-pr-decomposition` has the full order and the
recovery.

## 11. When you cannot push

- **The head is on a fork you cannot push to.** Push the rebased branch to a
  branch of your own: `git push <your-fork> "HEAD:refs/heads/rebased-<head>"`.
  Then comment on the PR with that branch, the rebased range, the resolution
  notes, and the three commands that put it on the author's branch:

  ```bash
  git fetch <your-fork> rebased-<head>
  git checkout <head> && git reset --hard FETCH_HEAD
  git push --force-with-lease origin <head>
  ```

- **The head belongs to a bot.** Dependabot owns its branch and overwrites
  edits on its next run. Comment `@dependabot rebase`, then poll
  `mergeable`. `gh-cli` has the details and the batching order.
- **The resolution needs a product decision.** Leave the branch alone.
  Describe the two behaviors, name what each side intended, and ask.

## 12. Abort and restore

```bash
git rebase --abort                       # during a rebase
git reset --hard "backup/pr-<PR>"        # before the push
```

After the push, use the undo in section 8. In every case finish with
`git status --short` printing nothing and `git worktree list` showing no
scratch worktree of yours.
