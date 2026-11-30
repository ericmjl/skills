#!/usr/bin/env bash
# Survey why a pull request branch conflicts with its base branch. Read-only:
# it fetches the two branches and prints facts; it changes no branch, no
# worktree, and nothing on GitHub.
#
# Usage:
#   pr_conflict_survey.sh --base <ref> --head <ref> [--pr <number> --repo <owner/repo>] [--no-fetch]
#
# The refs are usually remote-tracking refs, such as origin/main and
# origin/feature/x. With --pr, the script also prints GitHub's mergeable state
# and the repository's merge settings.
#
# Exit codes: 0 = the dry-run merge is clean, 1 = the dry-run merge conflicts,
# 2 = usage or environment error.
set -euo pipefail

BASE_REF=""
HEAD_REF=""
PR_NUMBER=""
REPO=""
FETCH=1

usage() {
  cat <<'EOF'
Usage:
  pr_conflict_survey.sh --base <ref> --head <ref> [--pr <number> --repo <owner/repo>] [--no-fetch]

Example:
  pr_conflict_survey.sh --base origin/main --head origin/feature/x --pr 48 --repo owner/repo
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --base)
      BASE_REF="${2:-}"
      shift 2
      ;;
    --head)
      HEAD_REF="${2:-}"
      shift 2
      ;;
    --pr)
      PR_NUMBER="${2:-}"
      shift 2
      ;;
    --repo)
      REPO="${2:-}"
      shift 2
      ;;
    --no-fetch)
      FETCH=0
      shift
      ;;
    -h | --help)
      usage
      exit 0
      ;;
    *)
      echo "Error: unknown argument '$1'" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [[ -z "${BASE_REF}" || -z "${HEAD_REF}" ]]; then
  echo "Error: --base and --head are required, for example --base origin/main --head origin/feature/x" >&2
  usage >&2
  exit 2
fi

if ! git rev-parse --git-dir >/dev/null 2>&1; then
  echo "Error: not inside a git repository. Run this from a checkout of the repository." >&2
  exit 2
fi

GIT_MAJOR="$(git --version | sed -E 's/git version ([0-9]+).*/\1/')"
GIT_MINOR="$(git --version | sed -E 's/git version [0-9]+\.([0-9]+).*/\1/')"
if [[ "${GIT_MAJOR}" -lt 2 || ( "${GIT_MAJOR}" -eq 2 && "${GIT_MINOR}" -lt 38 ) ]]; then
  echo "Error: git 2.38 or newer is required for 'git merge-tree --write-tree'; found $(git --version)." >&2
  exit 2
fi

# Fetch a branch so the survey reads fresh tips. Works for <remote>/<branch>
# refs; anything else (a SHA, a local branch) is used as it is.
fetch_ref() {
  local REF="$1"
  local REMOTE="${REF%%/*}"
  local BRANCH="${REF#*/}"
  if [[ "${FETCH}" -eq 0 || "${REF}" != */* || "${BRANCH}" == */* ]]; then
    return 0
  fi
  if git remote get-url "${REMOTE}" >/dev/null 2>&1; then
    git fetch --quiet "${REMOTE}" "+refs/heads/${BRANCH}:refs/remotes/${REMOTE}/${BRANCH}"
  fi
}
fetch_ref "${BASE_REF}"
fetch_ref "${HEAD_REF}"

BASE_SHA="$(git rev-parse --verify --quiet "${BASE_REF}^{commit}" || true)"
HEAD_SHA="$(git rev-parse --verify --quiet "${HEAD_REF}^{commit}" || true)"
if [[ -z "${BASE_SHA}" ]]; then
  echo "Error: cannot resolve base ref '${BASE_REF}'. Fetch it first or pass --no-fetch with a ref that exists." >&2
  exit 2
fi
if [[ -z "${HEAD_SHA}" ]]; then
  echo "Error: cannot resolve head ref '${HEAD_REF}'. Fetch it first or pass --no-fetch with a ref that exists." >&2
  exit 2
fi

MERGE_BASE="$(git merge-base "${BASE_SHA}" "${HEAD_SHA}")"
COUNTS="$(git rev-list --left-right --count "${BASE_SHA}...${HEAD_SHA}")"
BEHIND="${COUNTS%%[[:space:]]*}"
BEHIND="${BEHIND##* }"
AHEAD="${COUNTS##*[[:space:]]}"

echo "=== Refs ==="
echo "base       ${BASE_REF} -> $(git log --format='%h %s' -1 "${BASE_SHA}")"
echo "head       ${HEAD_REF} -> $(git log --format='%h %s' -1 "${HEAD_SHA}")"
echo "merge-base $(git log --format='%h %s' -1 "${MERGE_BASE}")"
echo "base-only commits (head is behind by): ${BEHIND}"
echo "head-only commits (head is ahead by):  ${AHEAD}"

echo
echo "=== Commits on the head, oldest first ==="
echo "'-' means the base already has the same change by content (git drops it in a rebase)."
echo "'+' means the change is not on the base. 'merge' marks a merge commit, which a rebase removes."
UPSTREAM_COUNT=0
while IFS= read -r COMMIT; do
  MARK="$(git cherry "${BASE_SHA}" "${HEAD_SHA}" | awk -v c="${COMMIT}" '$2 == c {print $1}')"
  PARENTS="$(git rev-list --parents -n 1 "${COMMIT}" | wc -w | tr -d ' ')"
  KIND=""
  if [[ "${PARENTS}" -gt 2 ]]; then
    KIND=" merge"
  fi
  if [[ "${MARK}" == "-" ]]; then
    UPSTREAM_COUNT=$((UPSTREAM_COUNT + 1))
  fi
  echo "${MARK:-?} $(git log --format='%h %s' -1 "${COMMIT}")${KIND}"
done < <(git rev-list --reverse "${BASE_SHA}..${HEAD_SHA}")
if [[ "${AHEAD}" -eq 0 ]]; then
  echo "(none: the head has no commits that the base lacks)"
fi

echo
echo "=== Files changed on both sides since the merge-base ==="
BOTH="$(comm -12 \
  <(git diff --name-only "${MERGE_BASE}" "${BASE_SHA}" | sort) \
  <(git diff --name-only "${MERGE_BASE}" "${HEAD_SHA}" | sort))"
if [[ -z "${BOTH}" ]]; then
  echo "(none)"
else
  echo "${BOTH}"
fi

echo
echo "=== Dry-run merge of the head into the base (the test GitHub runs) ==="
TREE_OUTPUT="$(git merge-tree --write-tree --name-only "${BASE_SHA}" "${HEAD_SHA}" 2>&1)" && MERGE_RC=0 || MERGE_RC=$?
CONFLICT_PATHS=()
if [[ "${MERGE_RC}" -eq 0 ]]; then
  echo "CLEAN: the merge applies without conflicts."
elif [[ "${MERGE_RC}" -eq 1 ]]; then
  # The first line is the tree id. Then come the conflicted paths, a blank
  # line, and git's informational messages.
  IN_LIST=1
  while IFS= read -r LINE; do
    if [[ -z "${LINE}" ]]; then
      IN_LIST=0
      continue
    fi
    if [[ "${IN_LIST}" -eq 1 ]]; then
      CONFLICT_PATHS+=("${LINE}")
    fi
  done < <(tail -n +2 <<<"${TREE_OUTPUT}")
  echo "CONFLICTS in ${#CONFLICT_PATHS[@]} file(s):"
  printf '  %s\n' "${CONFLICT_PATHS[@]}"
  echo "--- git's messages ---"
  sed -n '2,$p' <<<"${TREE_OUTPUT}" | grep -v '^$' | grep -vxF -e "$(printf '%s\n' "${CONFLICT_PATHS[@]}")" | sed 's/^/  /' || true
else
  echo "Error: 'git merge-tree' exited ${MERGE_RC}." >&2
  echo "${TREE_OUTPUT}" >&2
  exit 2
fi

if [[ "${PR_NUMBER}" != "" ]]; then
  echo
  echo "=== GitHub ==="
  if [[ -z "${REPO}" ]]; then
    REPO="$(gh repo view --json nameWithOwner --jq .nameWithOwner 2>/dev/null || true)"
  fi
  if [[ -z "${REPO}" ]]; then
    echo "Notice: --pr given without --repo, and the default repository is unknown; skipping the GitHub section." >&2
  else
    GH_ARGS=(--repo "${REPO}")
    gh pr view "${PR_NUMBER}" "${GH_ARGS[@]}" \
      --json number,title,state,isDraft,baseRefName,headRefName,headRefOid,mergeable,mergeStateStatus,reviewDecision,commits \
      --jq '"PR        #\(.number) \(.title)\nstate     \(.state) draft=\(.isDraft)\nbase      \(.baseRefName)\nhead      \(.headRefName) -> \(.headRefOid[0:8])\nGitHub    mergeable=\(.mergeable) mergeStateStatus=\(.mergeStateStatus) review=\(.reviewDecision)\ncommits   \(.commits | length)"'
    REMOTE_HEAD="$(gh pr view "${PR_NUMBER}" "${GH_ARGS[@]}" --json headRefOid --jq .headRefOid)"
    if [[ "${REMOTE_HEAD}" != "${HEAD_SHA}" ]]; then
      echo "Notice: GitHub's head ${REMOTE_HEAD:0:8} differs from ${HEAD_SHA:0:8}. Fetch the head branch again before you rebase." >&2
    fi
    PR_HEAD_BRANCH="$(gh pr view "${PR_NUMBER}" "${GH_ARGS[@]}" --json headRefName --jq .headRefName)"
    echo "merge methods: $(gh api "repos/${REPO}" --jq '"rebase=\(.allow_rebase_merge) squash=\(.allow_squash_merge) mergeCommit=\(.allow_merge_commit) autoDeleteBranch=\(.delete_branch_on_merge)"')"
    echo "open PRs based on this head branch: $(gh pr list "${GH_ARGS[@]}" --state open --base "${PR_HEAD_BRANCH}" --limit 100 --json number --jq 'map("#\(.number)") | if length == 0 then "none" else join(" ") end')"
  fi
fi

echo
if [[ "${MERGE_RC}" -eq 0 ]]; then
  echo "RESULT: CLEAN"
  if [[ "${BEHIND}" -gt 0 ]]; then
    echo "HINT: the merge is clean, but the head is ${BEHIND} commit(s) behind. A rebase is still needed when the repository requires up-to-date branches (mergeStateStatus BEHIND)."
  fi
  exit 0
fi
echo "RESULT: CONFLICTS in ${#CONFLICT_PATHS[@]} file(s)"
if [[ "${UPSTREAM_COUNT}" -gt 0 ]]; then
  echo "HINT: ${UPSTREAM_COUNT} commit(s) on the head are already on the base by content. GitHub's merge test counts them as conflicts; 'git rebase' drops them. Expect the rebased tree to equal the old head's tree."
fi
if [[ "${BEHIND}" -eq 0 ]]; then
  echo "HINT: the head is not behind the base. If GitHub reports CONFLICTING here, fetch both branches again."
fi
exit 1
