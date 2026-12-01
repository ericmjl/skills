# Worked example

The literal output of `scripts/check_rename_complete.sh` on a small scratch
repository. The SHAs are from that run.

**The repository.** Three live files use `load_users`: `app.py` (2 lines),
`app_test.py` (2 lines), and `README.md` (1 line). Three history files mention
it: `CHANGELOG.md`, `docs/archive/notes.md`, and `pkg/CHANGELOG.md`. The wave
renames it to `fetch_users` in the three live files. The history files stay.

---

## 1. The first run fails on a changelog that the exclusion list did not name

The exclusion list named the two history files that the author had in mind.

```text
$ check_rename_complete.sh --old load_users --new fetch_users --base main \
    --exclude CHANGELOG.md --exclude docs/archive
base: 87c6e5a201da203500b5056d21d7322533d6aede (main)
head: 44ac9a2336fd1a38a338e41825c87f168ab2be81 (HEAD)
old name: load_users
new name: fetch_users
excluded paths: CHANGELOG.md docs/archive

1. Control: the old name on the base. It must have hits.
   6 lines in 4 files: README.md (1), app.py (2), app_test.py (2), pkg/CHANGELOG.md (1)
   ok
2. Proof: the old name on the head, outside the excluded paths. It must have no hits.
   1 line in 1 file: pkg/CHANGELOG.md (1)
   FAIL: the old name is still on the head:
     pkg/CHANGELOG.md:1:- `load_users` moved to the root package.
   A hit that is a historical record belongs in --exclude. When the old name is part of a longer name that stays, add --word.
3. Control: the new name on the head. It must have hits.
   5 lines in 3 files: README.md (1), app.py (2), app_test.py (2)
   ok

RESULT: FAIL (1 of 3 checks failed)
```

The survivor is a changelog, so it belongs on the exclusion list. A bare file
name in a git pathspec matches the file at the root only, so the fix is a
glob, in quotes so that the shell does not expand it.

## 2. The same run passes with the glob

This is the output to quote in the pull request.

```text
$ check_rename_complete.sh --old load_users --new fetch_users --base main \
    --exclude '*CHANGELOG.md' --exclude docs/archive
base: 87c6e5a201da203500b5056d21d7322533d6aede (main)
head: 44ac9a2336fd1a38a338e41825c87f168ab2be81 (HEAD)
old name: load_users
new name: fetch_users
excluded paths: *CHANGELOG.md docs/archive

1. Control: the old name on the base. It must have hits.
   5 lines in 3 files: README.md (1), app.py (2), app_test.py (2)
   ok
2. Proof: the old name on the head, outside the excluded paths. It must have no hits.
   0 lines in 0 files
   ok
3. Control: the new name on the head. It must have hits.
   5 lines in 3 files: README.md (1), app.py (2), app_test.py (2)
   ok

RESULT: PASS
```

Checks 1 and 3 name the same three files with the same counts. Each of the
five lines that used `load_users` now uses `fetch_users`.

## 3. A caller that was not moved

On another branch, the wave moved `app.py` and `app_test.py` and forgot
`README.md`.

```text
$ check_rename_complete.sh --old load_users --new fetch_users --base main \
    --exclude '*CHANGELOG.md' --exclude docs/archive
base: 87c6e5a201da203500b5056d21d7322533d6aede (main)
head: 4594ac0301f8271f967b8a3cb6b3e474d1be2a4c (HEAD)
old name: load_users
new name: fetch_users
excluded paths: *CHANGELOG.md docs/archive

1. Control: the old name on the base. It must have hits.
   5 lines in 3 files: README.md (1), app.py (2), app_test.py (2)
   ok
2. Proof: the old name on the head, outside the excluded paths. It must have no hits.
   1 line in 1 file: README.md (1)
   FAIL: the old name is still on the head:
     README.md:3:`load_users` reads the user list. Call `load_users(path)`.
   A hit that is a historical record belongs in --exclude. When the old name is part of a longer name that stays, add --word.
3. Control: the new name on the head. It must have hits.
   4 lines in 2 files: app.py (2), app_test.py (2)
   ok

RESULT: FAIL (1 of 3 checks failed)
```

Check 3 agrees with check 2: `README.md` is missing from the new name as
well. This survivor is a real caller, so it goes back on the work list.

## 4. A search that cannot find the old name

The spelling in `--old` is wrong.

```text
$ check_rename_complete.sh --old load_usrs --new fetch_users --base main \
    --exclude '*CHANGELOG.md' --exclude docs/archive
base: 87c6e5a201da203500b5056d21d7322533d6aede (main)
head: 44ac9a2336fd1a38a338e41825c87f168ab2be81 (HEAD)
old name: load_usrs
new name: fetch_users
excluded paths: *CHANGELOG.md docs/archive

1. Control: the old name on the base. It must have hits.
   0 lines in 0 files
   FAIL: the search cannot find the old name before the change. Check the spellings in --old.
2. Proof: the old name on the head, outside the excluded paths. It must have no hits.
   0 lines in 0 files
   ok
3. Control: the new name on the head. It must have hits.
   5 lines in 3 files: README.md (1), app.py (2), app_test.py (2)
   ok

RESULT: FAIL (1 of 3 checks failed)
```

Check 2 passed because the search cannot find the name anywhere. That
pass means nothing, which is why check 1 has to pass first.

## 5. The old name is part of the new name

A second rename, on the same branch, changed `fetch_rate` to `fetch_rates` in
`rates.py`. The plain search for the old name also matches the new one.

```text
$ check_rename_complete.sh --old fetch_rate --new fetch_rates --base HEAD~1
base: 4c896436614da88e416168eb9ee1448bb0eb770e (HEAD~1)
head: 44ac9a2336fd1a38a338e41825c87f168ab2be81 (HEAD)
old name: fetch_rate
new name: fetch_rates

2. Proof: the old name on the head, outside the excluded paths. It must have no hits.
   2 lines in 1 file: rates.py (2)
   FAIL: the old name is still on the head:
     rates.py:1:def fetch_rates():
     rates.py:6:    return fetch_rates() * 2
   A hit that is a historical record belongs in --exclude. When the old name is part of a longer name that stays, add --word.

RESULT: FAIL (1 of 3 checks failed)
```

Both survivors are the new name. `--word` matches whole words only.

```text
$ check_rename_complete.sh --old fetch_rate --new fetch_rates --base HEAD~1 --word
base: 4c896436614da88e416168eb9ee1448bb0eb770e (HEAD~1)
head: 44ac9a2336fd1a38a338e41825c87f168ab2be81 (HEAD)
old name: fetch_rate
new name: fetch_rates

2. Proof: the old name on the head, outside the excluded paths. It must have no hits.
   0 lines in 0 files
   ok

RESULT: PASS
```

In the last two blocks, checks 1 and 3 are omitted. Both passed.
