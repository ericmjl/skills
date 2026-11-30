#!/usr/bin/env bash
# Verify that a rebased pull request branch still carries the changes it
# carried before the rebase. Read-only: it compares commits and never touches
# a worktree.
#
# Usage:
#   verify_rebase.sh <old-base> <old-head> <new-base> <new-head> [--allow-skipped <n>]
#
#   old-base, old-head   the base and the head as they were before the rebase
#   new-base, new-head   the base and the rebased head, such as origin/main and HEAD
#   --allow-skipped <n>  accept up to <n> old commits that are gone after the
#                        rebase, because the base already contains their change
#
# Checks: the new head sits on the new base; every old commit has a counterpart
# with the same patch, except commits you allow as skipped; no conflict markers
# remain in the files the pull request changes; the old and the new change agree
# file by file; and, when the new head is checked out here, the tree is clean
# and no rebase is in progress.
#
# Verdicts: PASS (a pure replay: the tree is identical to the old head),
# REVIEW (content differs, which is expected when you resolved real conflicts;
# the listed files must be exactly the files you resolved by hand), FAIL (a
# check failed; do not push).
#
# Exit codes: 0 = PASS or REVIEW, 1 = FAIL, 2 = usage or environment error.
set -euo pipefail

ALLOW_SKIPPED=0
POSITIONAL=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --allow-skipped)
      ALLOW_SKIPPED="${2:-}"
      if ! [[ "${ALLOW_SKIPPED}" =~ ^[0-9]+$ ]]; then
        echo "Error: --allow-skipped needs a number, got '${ALLOW_SKIPPED}'." >&2
        exit 2
      fi
      shift 2
      ;;
    -h | --help)
      sed -n '2,27p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    --*)
      echo "Error: unknown option '$1'" >&2
      exit 2
      ;;
    *)
      POSITIONAL+=("$1")
      shift
      ;;
  esac
done

if [[ ${#POSITIONAL[@]} -ne 4 ]]; then
  echo "Error: expected four revisions: <old-base> <old-head> <new-base> <new-head>." >&2
  sed -n '2,9p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' >&2
  exit 2
fi

resolve() {
  local SHA
  SHA="$(git rev-parse --verify --quiet "$1^{commit}" || true)"
  if [[ -z "${SHA}" ]]; then
    echo "Error: cannot resolve revision '$1'." >&2
    exit 2
  fi
  printf '%s' "${SHA}"
}

OLD_BASE="$(resolve "${POSITIONAL[0]}")"
OLD_HEAD="$(resolve "${POSITIONAL[1]}")"
NEW_BASE="$(resolve "${POSITIONAL[2]}")"
NEW_HEAD="$(resolve "${POSITIONAL[3]}")"

PROBLEMS=()
NOTES=()
TREE_IDENTICAL=0
if [[ "$(git rev-parse "${OLD_HEAD}^{tree}")" == "$(git rev-parse "${NEW_HEAD}^{tree}")" ]]; then
  TREE_IDENTICAL=1
fi

# The patch id of a commit, or of a file's diff. Empty for an empty patch.
patch_id_of_commit() {
  git show --binary --format= "$1" | git patch-id --stable | cut -d' ' -f1
}
patch_id_of_file() {
  git diff --binary "$1" "$2" -- "$3" | git patch-id --stable | cut -d' ' -f1
}

echo "=== Revisions ==="
echo "old  base $(git log --format='%h %s' -1 "${OLD_BASE}")"
echo "old  head $(git log --format='%h %s' -1 "${OLD_HEAD}")"
echo "new  base $(git log --format='%h %s' -1 "${NEW_BASE}")"
echo "new  head $(git log --format='%h %s' -1 "${NEW_HEAD}")"

echo
echo "=== 1. The new head sits on the new base ==="
if git merge-base --is-ancestor "${NEW_BASE}" "${NEW_HEAD}"; then
  echo "OK: the new base is an ancestor of the new head."
else
  echo "PROBLEM: the new base is NOT an ancestor of the new head. The rebase targeted an older base."
  PROBLEMS+=("new head is not on top of the new base")
fi
BEHIND_NEW_BASE="$(git rev-list --count "${NEW_HEAD}..${NEW_BASE}")"
echo "commits on the new base that the new head lacks: ${BEHIND_NEW_BASE}"
if [[ "${BEHIND_NEW_BASE}" -ne 0 ]]; then
  PROBLEMS+=("new head is ${BEHIND_NEW_BASE} commit(s) behind the new base")
fi

echo
echo "=== 2. Commits preserved (merge commits are left out; a rebase removes them) ==="
OLD_SHAS=()
OLD_IDS=()
while IFS= read -r COMMIT; do
  OLD_SHAS+=("${COMMIT}")
  OLD_IDS+=("$(patch_id_of_commit "${COMMIT}")")
done < <(git rev-list --reverse --no-merges "${OLD_BASE}..${OLD_HEAD}")
NEW_SHAS=()
NEW_IDS=()
while IFS= read -r COMMIT; do
  NEW_SHAS+=("${COMMIT}")
  NEW_IDS+=("$(patch_id_of_commit "${COMMIT}")")
done < <(git rev-list --reverse --no-merges "${NEW_BASE}..${NEW_HEAD}")
OLD_MERGES="$(git rev-list --merges --count "${OLD_BASE}..${OLD_HEAD}")"
NEW_MERGES="$(git rev-list --merges --count "${NEW_BASE}..${NEW_HEAD}")"
echo "old: ${#OLD_SHAS[@]} commit(s) + ${OLD_MERGES} merge commit(s); new: ${#NEW_SHAS[@]} commit(s) + ${NEW_MERGES} merge commit(s)."
if [[ "${NEW_MERGES}" -ne 0 ]]; then
  PROBLEMS+=("the new head still has ${NEW_MERGES} merge commit(s)")
fi

# Pair commits that have the same patch, keeping order. What is left over is
# paired by position: those are the commits where conflicts were resolved.
NEW_USED=()
for _ in "${NEW_SHAS[@]}"; do NEW_USED+=(0); done
PAIR_OF=() # for each old commit: index into NEW arrays, or -1
for _ in "${OLD_SHAS[@]}"; do PAIR_OF+=(-1); done
for O in "${!OLD_SHAS[@]}"; do
  for N in "${!NEW_SHAS[@]}"; do
    if [[ "${NEW_USED[$N]}" -eq 0 && -n "${OLD_IDS[$O]}" && "${OLD_IDS[$O]}" == "${NEW_IDS[$N]}" ]]; then
      PAIR_OF[O]=${N}
      NEW_USED[N]=1
      break
    fi
  done
done
for O in "${!OLD_SHAS[@]}"; do
  if [[ "${PAIR_OF[$O]}" -eq -1 ]]; then
    for N in "${!NEW_SHAS[@]}"; do
      if [[ "${NEW_USED[$N]}" -eq 0 ]]; then
        PAIR_OF[O]=${N}
        NEW_USED[N]=1
        break
      fi
    done
  fi
done

printf '  %-9s %-10s %-10s %s\n' "status" "old" "new" "subject"
SKIPPED=0
for O in "${!OLD_SHAS[@]}"; do
  N="${PAIR_OF[$O]}"
  if [[ "${N}" -eq -1 ]]; then
    STATUS="DROPPED"
    SKIPPED=$((SKIPPED + 1))
    printf '  %-9s %-10s %-10s %s\n' "${STATUS}" "$(git log --format=%h -1 "${OLD_SHAS[$O]}")" "-" "$(git log --format=%s -1 "${OLD_SHAS[$O]}")"
  elif [[ "${OLD_IDS[$O]}" == "${NEW_IDS[$N]}" ]]; then
    STATUS="same"
    printf '  %-9s %-10s %-10s %s\n' "${STATUS}" "$(git log --format=%h -1 "${OLD_SHAS[$O]}")" "$(git log --format=%h -1 "${NEW_SHAS[$N]}")" "$(git log --format=%s -1 "${OLD_SHAS[$O]}")"
  else
    STATUS="DIFFERS"
    printf '  %-9s %-10s %-10s %s\n' "${STATUS}" "$(git log --format=%h -1 "${OLD_SHAS[$O]}")" "$(git log --format=%h -1 "${NEW_SHAS[$N]}")" "$(git log --format=%s -1 "${OLD_SHAS[$O]}")"
  fi
done
for N in "${!NEW_SHAS[@]}"; do
  if [[ "${NEW_USED[$N]}" -eq 0 ]]; then
    STATUS="ADDED"
    printf '  %-9s %-10s %-10s %s\n' "${STATUS}" "-" "$(git log --format=%h -1 "${NEW_SHAS[$N]}")" "$(git log --format=%s -1 "${NEW_SHAS[$N]}")"
    if [[ "${TREE_IDENTICAL}" -eq 0 ]]; then NOTES+=("commit $(git log --format=%h -1 "${NEW_SHAS[$N]}") exists only after the rebase"); fi
  fi
done
if [[ "${SKIPPED}" -gt 0 ]]; then
  if [[ "${TREE_IDENTICAL}" -eq 1 ]]; then
    echo "OK: ${SKIPPED} old commit(s) gone, and the new head's tree is identical to the old head's, so the base already carried their change."
  elif [[ "${SKIPPED}" -le "${ALLOW_SKIPPED}" ]]; then
    echo "OK: ${SKIPPED} old commit(s) gone, within the ${ALLOW_SKIPPED} allowed."
  else
    echo "PROBLEM: ${SKIPPED} old commit(s) are gone after the rebase; ${ALLOW_SKIPPED} allowed."
    PROBLEMS+=("${SKIPPED} old commit(s) dropped by the rebase")
  fi
fi

echo
echo "=== 3. No conflict markers in the files the pull request changes ==="
PR_FILE_ARR=()
while IFS= read -r FILE; do
  [[ -n "${FILE}" ]] && PR_FILE_ARR+=("${FILE}")
done < <(git diff --name-only "${NEW_BASE}" "${NEW_HEAD}")
if [[ ${#PR_FILE_ARR[@]} -eq 0 ]]; then
  echo "PROBLEM: the new head changes no file relative to the new base."
  PROBLEMS+=("the rebased pull request is empty")
else
  MARKERS="$(git grep -n -E '^(<<<<<<< |>>>>>>> )' "${NEW_HEAD}" -- "${PR_FILE_ARR[@]}" || true)"
  if [[ -z "${MARKERS}" ]]; then
    echo "OK: no '<<<<<<<' or '>>>>>>>' lines in ${#PR_FILE_ARR[@]} changed file(s)."
  else
    echo "PROBLEM: conflict markers remain:"
    sed -E 's/^[0-9a-f]{40}://' <<<"${MARKERS}" | sed 's/^/  /'
    PROBLEMS+=("conflict markers remain in the new head")
  fi
fi

echo
echo "=== 4. Old head tree versus new head tree ==="
if [[ "${TREE_IDENTICAL}" -eq 1 ]]; then
  echo "IDENTICAL: the rebase was a pure replay. No content changed."
else
  echo "DIFFERS: content changed, as it does when conflicts were resolved."
  git diff --stat "${OLD_HEAD}" "${NEW_HEAD}" | sed 's/^/  /'
  NOTES+=("the tree differs from the old head")
fi

echo
echo "=== 5. The change before the rebase versus the change after it, file by file ==="
ALL_FILES="$(printf '%s\n%s\n' \
  "$(git diff --name-only "${OLD_BASE}" "${OLD_HEAD}")" \
  "$(git diff --name-only "${NEW_BASE}" "${NEW_HEAD}")" | sort -u | grep -v '^$' || true)"
CHANGED_FILES=()
while IFS= read -r FILE; do
  BEFORE_ID="$(patch_id_of_file "${OLD_BASE}" "${OLD_HEAD}" "${FILE}")"
  AFTER_ID="$(patch_id_of_file "${NEW_BASE}" "${NEW_HEAD}" "${FILE}")"
  if [[ -z "${AFTER_ID}" && -n "${BEFORE_ID}" ]]; then
    printf '  %-13s %s\n' "only-before" "${FILE}"
    CHANGED_FILES+=("${FILE}")
    if [[ "${TREE_IDENTICAL}" -eq 0 ]]; then NOTES+=("${FILE}: changed before the rebase, unchanged after it"); fi
  elif [[ -z "${BEFORE_ID}" && -n "${AFTER_ID}" ]]; then
    printf '  %-13s %s\n' "only-after" "${FILE}"
    CHANGED_FILES+=("${FILE}")
    if [[ "${TREE_IDENTICAL}" -eq 0 ]]; then NOTES+=("${FILE}: unchanged before the rebase, changed after it"); fi
  elif [[ "${BEFORE_ID}" == "${AFTER_ID}" ]]; then
    printf '  %-13s %s\n' "same" "${FILE}"
  else
    printf '  %-13s %s\n' "CHANGED" "${FILE}"
    CHANGED_FILES+=("${FILE}")
    if [[ "${TREE_IDENTICAL}" -eq 0 ]]; then NOTES+=("${FILE}: its patch changed in the rebase"); fi
  fi
done <<<"${ALL_FILES}"
if [[ "${TREE_IDENTICAL}" -eq 1 && ${#CHANGED_FILES[@]} -gt 0 ]]; then
  echo "Files whose patch differs: ${#CHANGED_FILES[@]} of $(wc -l <<<"${ALL_FILES}" | tr -d ' '). The tree is identical, so the difference comes from commits the base already carried, not from a hand edit."
elif [[ ${#CHANGED_FILES[@]} -gt 0 ]]; then
  echo "Files with a different patch: ${#CHANGED_FILES[@]} of $(wc -l <<<"${ALL_FILES}" | tr -d ' '). These must be exactly the files where conflicts were resolved."
else
  echo "Every file carries the same patch as before."
fi

echo
echo "=== 6. The checkout, when the new head is checked out here ==="
CHECKED_OUT="$(git rev-parse --verify --quiet HEAD || true)"
if [[ "${CHECKED_OUT}" == "${NEW_HEAD}" ]]; then
  REBASE_DIR="$(git rev-parse --git-path rebase-merge)"
  APPLY_DIR="$(git rev-parse --git-path rebase-apply)"
  if [[ -d "${REBASE_DIR}" || -d "${APPLY_DIR}" ]]; then
    echo "PROBLEM: a rebase is still in progress."
    PROBLEMS+=("rebase still in progress")
  else
    echo "OK: no rebase in progress."
  fi
  if [[ -z "$(git status --porcelain)" ]]; then
    echo "OK: the working tree is clean."
  else
    echo "PROBLEM: uncommitted changes:"
    git status --short | sed 's/^/  /'
    PROBLEMS+=("working tree is not clean")
  fi
else
  echo "(skipped: HEAD here is $(git log --format=%h -1 "${CHECKED_OUT}"), not the new head)"
fi

echo
if [[ ${#PROBLEMS[@]} -gt 0 ]]; then
  echo "VERDICT: FAIL"
  for P in "${PROBLEMS[@]}"; do echo "  - ${P}"; done
  exit 1
fi
if [[ ${#NOTES[@]} -eq 0 ]]; then
  echo "VERDICT: PASS"
  echo "The rebased head's tree is identical to the old head's: a pure replay on the new base."
  exit 0
fi
echo "VERDICT: REVIEW"
for N in "${NOTES[@]}"; do echo "  - ${N}"; done
echo "Content differs from the old head. Confirm that each listed file and commit is one where you resolved a conflict by hand, then push with a lease."
exit 0
