---
name: no-shims
description: "Change an existing design in one wave: move every caller to the new path and delete the old one, instead of leaving a compat alias, deprecated wrapper, fallback branch, or redirect stub beside it. Use when the user asks to rename, move, or replace something that existing code already depends on (a function, type, file, module, CLI flag, config key, schema field, dependency major version, or skill), or says 'no shims', 'full scale change', 'rename it everywhere', 'migrate the callers', 'don't leave the old path', or 'do it properly'. Five steps: the gate (who depends on the old path from outside the change), the reference list, the end-state design, small commits, and a search script that proves the old name is gone. Covers the one exception, a named bridge with a removal date. Not for adding something new, and not a reason to drop validation or to break users without their decision."
license: MIT
---

# No shims

One rule: when a new design replaces an old one, move every caller to the new
path and delete the old path in the same wave. A compat alias, a deprecated
wrapper, a fallback branch, and a redirect stub each keep two designs alive.

"Full scale" describes the wave, not the commit. Design the end state as a
whole. Deliver it in small commits that each pass the checks.

The rule and its companion ideas come from `poteto/noodle` and
`poteto/brainmaxxing` (MIT). See
[references/THIRD_PARTY_NOTICES.md](references/THIRD_PARTY_NOTICES.md).

## Usage

Use this skill when a change replaces something that already has callers:

- A rename, such as `fetch_rate` to `fetch_rates`, or a skill that moves to a
  new folder.
- A removed flag, config key, env var, route, or endpoint.
- A new data model, storage format, or schema field that supersedes an old one.
- A dependency upgrade across a major version.
- A corrected name that has to reach docs, fixtures, and comments.

Do not use it when:

- You only add something. Nothing old is replaced.
- The old path has a dependent outside the repo, and the user has not said
  whether to break it. Stop at the gate in step 0 and ask.
- You are editing a historical record: a changelog, release notes, archived
  docs, or a migration that already ran. Those describe what was true. They
  stay.
- You read the rule as a reason to drop validation or error handling. It is
  about old paths, not about boundaries.

## Requirements

- `git`, and a checkout where you can commit.
- The repo's check command: tests, lint, typecheck, or build. Every commit in
  the wave must pass it.
- The commit or branch the wave started from. The proof compares against it.

## What It Does

Five steps:

0. **Gate.** List who depends on the old path from outside the change.
1. **List references.** Find every use of the old name, in every file type.
2. **Design the end state.** Ask what you would have built on day one.
3. **Deliver in small commits.** Move the callers, then delete the old path.
4. **Prove it.** A search for the old name returns nothing outside the
   exclusion list, and the same search finds hits on the base commit.

The output is one wave with one path left, and a quoted search result that
shows it.

## How It Works

### Step 0 — Gate: who depends on the old path?

Write the change in one line: "`OLD` becomes `NEW`. `OLD` must not survive in
`SCOPE`."

Then list everyone who depends on the old path:

- **Inside the repo**: code, tests, fixtures, scripts, config, docs, generated
  files, and comments. You will move all of these.
- **Published consumers**: other repos, packages that import this one, and
  downstream CI.
- **Durable state**: config files in users' homes, caches, database rows, and
  any serialized format that the new code has to read.
- **What people type**: CLI flags and subcommands, env vars, URL routes, and
  skill names that users or other agents invoke.
- **Automation**: cron jobs, CI workflows, scheduled tasks, and other agents'
  config files that call the old path by name.

The first group moves with the wave. A hit in any other group is a dependent
outside the repo. Decide:

- **Nothing outside the repo depends on it.** Run the full wave. No bridge.
- **Something outside depends on it.** That is the user's decision. Show the
  list, and offer two options for each dependent: a clean break (remove the old
  path, write a release note, bump the version) or a bridge (see below).

A feature flag that keeps the old path runnable is a bridge. Treat it as one.

### Step 1 — List every reference

Search for each spelling the name takes, in every tracked file:

```bash
git grep -n -I -e 'old_name' -e 'old-name' -e 'OldName' -e 'OLD_NAME'
git ls-files | grep -i 'old-name'   # file and directory names
```

Mark each hit in one of three ways:

- **move**: it should use the new path.
- **delete**: it exists only to support the old path.
- **leave**: it is a historical record (see Usage). This list is your
  exclusion list for step 4. Write it down before the last search.

When a file is generated, change its source, not the output.

### Step 2 — Design the end state

Ask: "If this had been the design on day one, what would exist?" The answer
usually removes more than the name:

- the branch that handled the old format
- the fallback config key, and the alias table that accepted it
- the `try`/`except` around the old import
- the tests that pinned the old behavior
- the "legacy" comments and the deprecation notes

When the old path was a flag or a key that people type, replace it with a
clear error, not with silence. A user who types the old flag should get an
error that names it.

When the repo keeps design docs, carry the change through them with
`design-driven-dev`: design docs, requirements, tests, then code.

### Step 3 — Deliver in small commits

- Each commit passes the checks. No commit leaves a caller half-moved.
- Use `git mv` for a renamed file, so that history follows it.
- Update a test in the same commit as the code that it tests. Delete tests
  that only pinned the old implementation.
- A mechanical rename is usually one commit, because the middle states do not
  build. A real migration is a series: add the new path, move callers batch by
  batch, delete the old path, then clean up docs, fixtures, and flags.
- The old path may exist between commits of the wave. It must not exist at the
  end of the wave.
- When the wave is too large for one review, split it with
  `stacked-pr-decomposition`. The last PR in the stack deletes the old path.

### Step 4 — Prove that the old path is gone

Done means that a search for the old name returns nothing outside the
exclusion list. Run the check at the last commit of the wave:

```bash
bash scripts/check_rename_complete.sh \
  --old 'old_name,old-name,OldName,OLD_NAME' \
  --new 'new_name' \
  --base main \
  --exclude CHANGELOG.md --exclude docs/archive
```

The script runs three searches and prints `RESULT: PASS` or `RESULT: FAIL`:

1. **Control.** The old name on the base commit. It must have hits. A search
   that cannot find the old name before the change proves nothing after it.
2. **Proof.** The old name on the head, outside the exclusions. It must have
   no hits.
3. **Control.** The new name on the head. It must have hits.

Compare the file lists in checks 1 and 3. For a pure rename they name the
same files with the same counts, which shows that each caller moved.

Read the survivors when the proof fails:

- A hit that is a historical record goes on the exclusion list. A bare file
  name in a pathspec matches the file at the root only. Use `'*CHANGELOG.md'`,
  in quotes, to reach one in a subdirectory.
- A hit that is a real caller goes back on the work list.
- When the old name is part of a longer name that stays (`fetch_rate` inside
  `fetch_rates`), add `--word`.

Quote the output of the passing run in the PR. It carries the base and head
SHAs, the exclusion list, and the three counts. A filled-in example is in
[references/worked-example.md](references/worked-example.md).

### The exception: a bridge

A bridge is allowed only when the gate found a dependent outside the repo,
and the user chose not to break it yet. A bridge has four properties:

- **Named.** A comment on it says who still depends on it and when it goes.
- **Not the default.** New callers use the new path. Nothing new calls the
  bridge.
- **One-way, and run once, for data.** Import the old state on first use,
  write the new format at once, and never read the old again. A permanent read
  of both formats is a dual path, not a bridge.
- **Scheduled for removal.** It has a removal commit, an issue, or a date.
  When the wave is a stack, the last PR removes it.

## Related skills

- `design-driven-dev` — carries a design change through the doc chain.
- `audit-before-rewrite` — lists what a wholesale file rewrite must keep.
- `stacked-pr-decomposition` — delivers a large wave as a stack of PRs.
- `atomic-commits` — splits a dirty tree into one commit per change.
- `prove-work-done` — the evidence for a completed rename, in its recipes.
- `pr-review` — flags a leftover compat path in review.
- `resolve-pr-conflicts` — after a rebase, the base's new name applies to the
  PR's code too.
