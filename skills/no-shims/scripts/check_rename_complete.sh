#!/usr/bin/env bash
# Check that a rename or migration is complete: the old name is gone from the
# head commit, the new name is on it, and the old-name search can find hits
# on the base commit. The last check is the control. A search that cannot find
# the old name before the change proves nothing when it finds nothing after.
#
# Read-only: it searches two commits and prints facts. It changes no file, no
# branch, and nothing on GitHub.
#
# Usage:
#   check_rename_complete.sh --old <name[,name...]> --new <name> --base <rev>
#                             [--head <rev>] [--exclude <pathspec>]... [--word]
#
#   --old      every spelling of the old name, as fixed strings: old_name,OldName
#   --new      the new name, as one fixed string
#   --base     the commit or branch the wave started from
#   --head     the commit to check. Default: HEAD
#   --exclude  a path that may keep the old name because it records history,
#              such as CHANGELOG.md. A git pathspec, so '*CHANGELOG.md' also
#              matches one in a subdirectory. Repeatable.
#   --word     match whole words only. Use it when the old name is part of a
#              longer name that stays (fetch_rate inside fetch_rates).
#
# The script searches the commits, not the working tree. Commit the wave first.
#
# Exit codes: 0 = complete, 1 = a check failed, 2 = usage or environment error.
set -euo pipefail
# Keep the sort order and the messages the same on every machine: the output
# is quoted as evidence in a pull request.
export LC_ALL=C

OLD=""
NEW=""
BASE=""
HEAD_REV="HEAD"
WORD=""
# The excludes live in an array, but emptiness is tracked by a counter:
# bash 3.2 with `set -u` cannot expand or test an empty array.
EXCLUDES=()
EXCLUDE_COUNT=0
EXCLUDE_DISPLAY=""

print_usage() {
  sed -n '/^# Usage:/,/^# Exit codes:/p' "$0" | sed 's/^# \{0,1\}//'
}

usage() {
  if [ -n "${1:-}" ]; then
    echo "Error: $1" >&2
  fi
  print_usage >&2
  exit 2
}

need_value() {
  if [ "$2" -lt 2 ]; then
    usage "$1 needs a value"
  fi
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --old)
      need_value "$1" "$#"
      OLD="$2"
      shift 2
      ;;
    --new)
      need_value "$1" "$#"
      NEW="$2"
      shift 2
      ;;
    --base)
      need_value "$1" "$#"
      BASE="$2"
      shift 2
      ;;
    --head)
      need_value "$1" "$#"
      HEAD_REV="$2"
      shift 2
      ;;
    --exclude)
      need_value "$1" "$#"
      EXCLUDES+=("$2")
      EXCLUDE_COUNT=$((EXCLUDE_COUNT + 1))
      EXCLUDE_DISPLAY="${EXCLUDE_DISPLAY:+$EXCLUDE_DISPLAY }$2"
      shift 2
      ;;
    --word)
      WORD=1
      shift
      ;;
    -h | --help)
      print_usage
      exit 0
      ;;
    *)
      usage "unknown argument: $1"
      ;;
  esac
done

[ -n "$OLD" ] || usage "--old is required"
[ -n "$NEW" ] || usage "--new is required"
[ -n "$BASE" ] || usage "--base is required"
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || usage "not inside a git work tree"

if ! BASE_SHA="$(git rev-parse --verify --quiet "$BASE^{commit}")"; then
  usage "commit not found: $BASE"
fi
if ! HEAD_SHA="$(git rev-parse --verify --quiet "$HEAD_REV^{commit}")"; then
  usage "commit not found: $HEAD_REV"
fi

OLD_ARGS=()
OLD_SPELLINGS="$OLD,"
while [ -n "$OLD_SPELLINGS" ]; do
  SPELLING="${OLD_SPELLINGS%%,*}"
  OLD_SPELLINGS="${OLD_SPELLINGS#*,}"
  if [ -n "$SPELLING" ]; then
    OLD_ARGS+=(-e "$SPELLING")
  fi
done
NEW_ARGS=(-e "$NEW")

# search SHA PATTERN_ARGS... : print one "path:line:content" line per hit
# outside the excluded paths. Prints nothing when there are no hits.
search() {
  local sha="$1"
  shift
  local args=() ex out status
  if [ -n "$WORD" ]; then
    args+=(-w)
  fi
  args+=(-n -I -F "$@" "$sha" -- .)
  if [ "$EXCLUDE_COUNT" -gt 0 ]; then
    for ex in "${EXCLUDES[@]}"; do
      args+=(":!$ex")
    done
  fi
  # git grep exits with 1 when it finds nothing. That is a result, not an error.
  status=0
  out="$(git grep "${args[@]}" | awk -v skip="$sha:" '{print substr($0, length(skip) + 1)}')" || status=$?
  if [ "$status" -gt 1 ]; then
    echo "Error: the search failed on $sha (git grep exit $status)" >&2
    return 1
  fi
  if [ -n "$out" ]; then
    printf '%s\n' "$out"
  fi
}

# summarize HITS : "N lines in M files: a.py (3), b.py (1)"
summarize() {
  if [ -z "$1" ]; then
    echo "0 lines in 0 files"
    return 0
  fi
  printf '%s\n' "$1" | awk -F: '{print $1}' | sort | uniq -c | awk '
    {
      count = $1
      $1 = ""
      sub(/^ +/, "")
      files[++n] = $0 " (" count ")"
      total += count
    }
    END {
      if (n == 0) { print "0 lines in 0 files"; exit }
      list = ""
      for (i = 1; i <= n && i <= 10; i++) {
        list = list (i > 1 ? ", " : "") files[i]
      }
      if (n > 10) { list = list ", and " (n - 10) " more" }
      printf "%d %s in %d %s: %s\n", total, (total == 1 ? "line" : "lines"), n, (n == 1 ? "file" : "files"), list
    }'
}

if ! BASE_HITS="$(search "$BASE_SHA" "${OLD_ARGS[@]}")"; then exit 2; fi
if ! HEAD_HITS="$(search "$HEAD_SHA" "${OLD_ARGS[@]}")"; then exit 2; fi
if ! NEW_HITS="$(search "$HEAD_SHA" "${NEW_ARGS[@]}")"; then exit 2; fi

echo "base: $BASE_SHA ($BASE)"
echo "head: $HEAD_SHA ($HEAD_REV)"
echo "old name: $OLD"
echo "new name: $NEW"
if [ "$EXCLUDE_COUNT" -gt 0 ]; then
  echo "excluded paths: $EXCLUDE_DISPLAY"
fi
if [ "$HEAD_REV" = "HEAD" ] && [ -n "$(git status --porcelain)" ]; then
  echo "note: the working tree has uncommitted changes. This check reads the commit, not the working tree."
fi

FAILURES=0

echo
echo "1. Control: the old name on the base. It must have hits."
echo "   $(summarize "$BASE_HITS")"
if [ -z "$BASE_HITS" ]; then
  echo "   FAIL: the search cannot find the old name before the change. Check the spellings in --old."
  FAILURES=$((FAILURES + 1))
else
  echo "   ok"
fi

echo "2. Proof: the old name on the head, outside the excluded paths. It must have no hits."
echo "   $(summarize "$HEAD_HITS")"
if [ -n "$HEAD_HITS" ]; then
  echo "   FAIL: the old name is still on the head:"
  printf '%s\n' "$HEAD_HITS" | sed 's/^/     /'
  echo "   A hit that is a historical record belongs in --exclude. When the old name is part of a longer name that stays, add --word."
  FAILURES=$((FAILURES + 1))
else
  echo "   ok"
fi

echo "3. Control: the new name on the head. It must have hits."
echo "   $(summarize "$NEW_HITS")"
if [ -z "$NEW_HITS" ]; then
  echo "   FAIL: the new name is not on the head. Check --new."
  FAILURES=$((FAILURES + 1))
else
  echo "   ok"
fi

echo
if [ "$FAILURES" -eq 0 ]; then
  echo "RESULT: PASS"
  exit 0
fi
echo "RESULT: FAIL ($FAILURES of 3 checks failed)"
exit 1
