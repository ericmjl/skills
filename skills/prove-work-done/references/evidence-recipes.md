# Evidence recipes

Commands for the steps in `SKILL.md`. Names, ports, and paths are examples.
Adapt them to the repo, and run them from a checkout at the PR's head.

## Contents

- [Pin the commit and its checks](#pin-the-commit-and-its-checks)
- [Run the same probe on base and head](#run-the-same-probe-on-base-and-head)
- [Mutation check for new tests](#mutation-check-for-new-tests)
- [Before/after screenshots with Playwright](#beforeafter-screenshots-with-playwright)
- [Search for every reference to what was removed](#search-for-every-reference-to-what-was-removed)
- [Prove that a rename or migration is complete](#prove-that-a-rename-or-migration-is-complete)
- [Check that test and prod share a code path](#check-that-test-and-prod-share-a-code-path)
- [Look at what CI rendered](#look-at-what-ci-rendered)
- [Ask for a credential](#ask-for-a-credential)
- [Post the evidence on the PR](#post-the-evidence-on-the-pr)
- [Leave nothing behind](#leave-nothing-behind)

## Pin the commit and its checks

Step 2. One call gives the PR's head SHA, its merge state, and each check on
that SHA.

```bash
gh pr view <PR> --json url,headRefOid,mergeable,mergeStateStatus,statusCheckRollup \
  --jq '{url, headSha: .headRefOid[0:7], mergeable, mergeStateStatus,
         checks: [.statusCheckRollup[]? | {name: (.name // .context),
                                          status: (.status // .state), conclusion}]}'
```

Then confirm that the checkout is the pushed head:

```bash
git fetch origin <branch>
git rev-parse HEAD origin/<branch>   # the two lines must match
git diff origin/<branch> --stat      # must print nothing
git status --short                   # must print nothing
```

When the head moved after you took evidence, every result is stale. Take it
again on the new SHA.

## Run the same probe on base and head

Steps 3 and 4. Write the probe once. Run it against the deployed base branch
and against the deployed PR head. Print the status code and the start of the
body, so that the report can quote them.

```bash
probe() {
  local code
  code=$(curl -s -o /tmp/proof-body -w '%{http_code}' "$@")
  echo "$code $(head -c 200 /tmp/proof-body)"
}

BASE_URL=https://app-main.example.com     # the base branch, deployed
HEAD_URL=https://app-pr-48.example.com    # the PR head, deployed

for target in "$BASE_URL" "$HEAD_URL"; do
  echo "== $target"
  echo "-- anonymous"
  probe "$target/api/contacts/export"
  echo "-- wrong credential"
  probe -H 'Authorization: Bearer not-a-real-token' "$target/api/contacts/export"
  echo "-- right credential (positive control)"
  probe -H "Authorization: Bearer $(cat "$TOKEN_FILE")" "$target/api/contacts/export"
done
rm -f /tmp/proof-body
```

The third call is the positive control. It must succeed on both targets. When
it returns a count, compare that count with the other target: a mismatch shows
a difference between the environments.

## Mutation check for new tests

Step 3. A test run that is expected to fail must sit inside an `if`. A bare
run aborts a `set -e` script before you can record the result.

```bash
run_tests() {
  if npm test -- "$1"; then echo "RESULT: green"; else echo "RESULT: red"; fi
}

run_tests test/limit.test.js                 # new tests on the new code: green
git checkout origin/main -- lib/limit.js     # the old implementation
run_tests test/limit.test.js                 # the new tests must go red here
git checkout HEAD -- lib/limit.js            # restore the new implementation
```

Both restores take the file from `HEAD`, so they rely on Step 2: the new code
is committed and pushed. For code that is not committed yet, copy the file to
`/tmp` before the first checkout, and copy it back afterwards.

Then break one guarded thing at a time. Edit the implementation, run the tests,
and restore the file:

```bash
# ... edit lib/limit.js ...
run_tests test/limit.test.js                 # exactly one test goes red
git checkout -- lib/limit.js
git status --short                           # must print nothing
```

Record the failure message for each break. It should name the part that you
broke.

## Before/after screenshots with Playwright

Step 3, for any claim whose result a person can see. Serve the base branch and
the head on two ports, then capture the same route on both with one script.

```bash
git worktree add /tmp/app-base origin/main
(cd /tmp/app-base && npm run dev -- --port 4701 &)
npm run dev -- --port 4702 &
mkdir -p out

# 1280x720 at 150% zoom gives an 853px viewport.
node shot.mjs http://127.0.0.1:4701/contacts out/before-853.png 853 h1
node shot.mjs http://127.0.0.1:4702/contacts out/after-853.png  853 h1

# A surface that should not change must hash the same on both. When the hashes
# differ, open both images before you call it a change: a live clock or other
# content that updates itself differs between two captures.
shasum -a 256 out/before-*.png out/after-*.png
```

`shot.mjs` captures one page and prints the DOM facts beside it:

```js
// Capture one page at one viewport and print the DOM facts beside it.
// Usage: node shot.mjs <url> <outFile> <viewportWidth> [waitSelector]
import { chromium } from "playwright";

const [url, out, width = "1280", waitSelector] = process.argv.slice(2);
const browser = await chromium.launch();
const page = await browser.newPage({
  viewport: { width: Number(width), height: 800 },
  deviceScaleFactor: 2,
});
const errors = [];
page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
page.on("pageerror", (e) => errors.push(String(e)));
await page.goto(url, { waitUntil: "networkidle" });
if (waitSelector) await page.waitForSelector(waitSelector);
await page.screenshot({ path: out, animations: "disabled" });
const facts = await page.evaluate(() => ({
  path: location.pathname,
  title: document.title,
  scrollWidth: document.documentElement.scrollWidth,
  clientWidth: document.documentElement.clientWidth,
  links: [...document.querySelectorAll("a")].map((a) => a.getAttribute("href")),
  buttons: [...document.querySelectorAll("button")].map((b) => b.innerText.trim()),
  headers: [...document.querySelectorAll("th")].map((t) => t.innerText.trim()),
}));
console.log(JSON.stringify({ out, ...facts, errors }, null, 2));
await browser.close();
```

Edit the `facts` object to report what the claim is about: the buttons that a
guest can see, the order of sections, or `scrollWidth` against `clientWidth`.

A pair is evidence only when the two images are taken the same way, so that
every difference between them comes from the PR. Hold these constant:

- **Route and state.** The same path, query, tab, open menu, and scroll
  position. Wait for an element that exists on both versions, never for the
  one that the PR adds.
- **Viewport.** The same width, height, and zoom on both. Use the width that
  the requirement names.
- **Role and account.** Sign in as the same user, with the same role, on both.
  A pair with a guest on the base and an owner on the head proves nothing.
- **Data.** The same record, or a seed that gives the same rows. When the two
  environments hold different data, say so beside the images.
- **Theme and motion.** The same color scheme. No live clock, video, or feed
  that updates itself in the frame. The script stops CSS animations.

Then open both images with your image-reading tool. Confirm that they differ
in the claimed way. Read the rest of each frame for a change that the PR does
not claim, and report one as a finding. Crop both to the region that the
claim is about, or draw a box around it. When the repo requires an image
format, convert after capture:

```bash
magick out/after-853.png -define webp:lossless=true out/after-853.webp
```

## Search for every reference to what was removed

Step 3, for a removal. Search for each form of the name across every file
type, including data, fixtures, snapshots, and scripts:

```bash
rg -n --hidden -g '!.git' \
  -e 'legacyExports' \         # the identifier
  -e 'legacy-exports-2026' \   # the string value that it may hide behind
  -e 'LEGACY_EXPORTS_ID' .     # the constant that held the value
rg -n --hidden -g '!.git' -i 'legacy.?exports' .   # any other spelling
```

On the base branch, the same search must find the references that the PR
removes. On the head, it must print nothing outside the files that the PR
touched. Quote both results.

When the PR renames or migrates the symbol instead of removing it, the callers
also have to move. Use the next section.

## Prove that a rename or migration is complete

Step 3, for a change that replaces `OLD` with `NEW`. The claim has two
halves: `OLD` is gone, and each former caller now uses `NEW`. One search
answers the first half. Its result counts only when the same search finds
`OLD` on the base.

Write the exclusion list before the last search. It names the files that may
keep the old name because they record history: the changelog, the release
notes, archived docs, a migration that already ran. A hit outside that list is
a caller that was not moved.

```bash
# search REV OUTFILE PATTERN... : write one "REV:path:line:content" line per
# hit to OUTFILE. git grep exits with 1 when it finds nothing, so a bare run
# would abort a `set -e` script. Treat 1 as "no hits". Report anything higher.
search() {
  local rev="$1" out="$2" status=0
  shift 2
  git grep -n -I "$@" "$rev" -- . ':!CHANGELOG.md' ':!docs/archive' >"$out" || status=$?
  if [ "$status" -gt 1 ]; then
    echo "git grep failed on $rev: exit $status"
    return 1
  fi
  echo "$(wc -l <"$out" | tr -d ' ') lines in $out"
}

OLD=(-e 'old_name' -e 'old-name' -e 'OldName')

search origin/main /tmp/proof-old-base "${OLD[@]}"    # control: must be above zero
search HEAD /tmp/proof-old-head "${OLD[@]}"           # proof: must be zero
search HEAD /tmp/proof-new-head -e 'new_name'         # control: must be above zero
```

The two pathspecs after `--` are the exclusion list. A bare file name matches
the file at the root only. Use `':!*CHANGELOG.md'` for one in a subdirectory.

For a pure rename, the old name on the base and the new name on the head name
the same files with the same counts. Compare them:

```bash
cut -d: -f2 /tmp/proof-old-base | sort | uniq -c
cut -d: -f2 /tmp/proof-new-head | sort | uniq -c
```

A renamed file shows as one rename, not as a delete beside an add:

```bash
git diff --stat -M --summary origin/main HEAD | (grep '^ rename' || echo "no rename detected")
```

A removed flag, key, or route fails with an error that names it. The new one
still works:

```bash
./app --old-flag || echo "exit $?"     # the negative result: an error that names the flag
./app --new-flag || echo "exit $?"     # the positive control
```

When the old name is part of the new one (`fetch_rate` inside `fetch_rates`),
add `-w` to each search, so that it matches whole words only.

`no-shims` ships the three searches as `scripts/check_rename_complete.sh`. It
prints the SHAs, the exclusion list, and a per-file count for each search.

## Check that test and prod share a code path

Step 4. A proof on the preview carries over to prod only when the two run the
same code. Search for places where the code branches on the environment:

```bash
rg -n "VERCEL_ENV|NODE_ENV|import\.meta\.env\.MODE" -g '!*.test.*' src
rg -n "process\.env\.[A-Z_]*(ENV|STAGE|PROD)|isProd|isPreview" -g '!*.test.*' .
```

Read each hit. An intentional branch fails safe, as when prod refuses a demo
sign-in. Any other branch is a gap in parity. Name it in the report.

## Look at what CI rendered

Step 4, when a check passes locally and fails in CI. Do not call it a flake.

```bash
gh run list --branch <branch> --limit 5 \
  --json databaseId,workflowName,conclusion,headSha
gh run view <RUN> --log-failed | grep -iE 'error|fail|expect' | head -30
gh run download <RUN> -n <artifact-name> -D /tmp/ci-artifacts
```

Open the artifact with your image-reading tool or your editor. A screenshot
from the CI runner often shows a difference in fonts or layout that a local
run cannot reproduce.

## Ask for a credential

Step 4, for an environment behind sign-in.

1. Ask through the harness's secret-request tool. Request one field at a
   time: the email first, then the password.
2. Choose delivery to a file. Use the value inside the one command that needs
   it, as in `"$(cat "$FILE")"`. Delete the file afterwards.
3. A value that you paste into a tool argument is kept in the session log.
   When the only way to sign in is to type the value through a tool, stop.
   Give the user the URL, and let them sign in.

## Post the evidence on the PR

Step 6. Write the report to a file. Head it with the head SHA.

```bash
gh pr comment <PR> --body-file /tmp/proof.md
```

When the repo keeps evidence in git, commit the images there and embed a raw
URL that is pinned to the SHA. Then confirm that each one resolves:

```bash
for url in $(grep -oE 'https://raw\.githubusercontent\.com/[^)]+' /tmp/proof.md); do
  curl -s -o /dev/null -w '%{http_code}\n' -L \
    -H "Authorization: token $(gh auth token)" "$url"
done
```

When the repo has no place for committed images, attach them in the browser
the way a person does: open the PR, drag each image into the comment box, and
type its caption.

## Leave nothing behind

Step 6.

```bash
pkill -f '<dev server command>' || true
git worktree remove /tmp/app-base
rm -rf /tmp/proof-* /tmp/ci-artifacts
git checkout -- <generated files>
git status --short      # must print nothing
```

Also sign out of any session that you opened, and close any tab that you
opened.
