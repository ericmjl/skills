# Escalation examples

Before/after pairs by task type. Each one shows the ask as given, then Level 2
(Delusional, the default) and Level 3 (Boil the ocean). The moves each version
uses are named in brackets after it.

## Performance

- **As given:** "The app feels slow to open on my phone."
- **Level 2:** "Cut the data an app open loads by 80%. Iterate until each of
  these seven real threads opens under 300 KB. Prove it with a before/after
  table for each thread in the pull request. Work on a branch; do not merge."
  [number, until, proof]
- **Level 3:** "Opening the app should need no server round trip: show the
  last view from the device at once and reconcile in the background. Iterate
  until a cold open on a bad connection takes under one second, proven by a
  screencast on a throttled phone." [scope, number, until, proof]

## Test suite

- **As given:** "Some tests are flaky."
- **Level 2:** "Purge every test that gives no clear signal: timers, basic DOM
  checks, and things the types already prove. Halve the time the suite takes.
  Don't come back until the pull request is open, green, and faster, with the
  before/after times in its description." [purge, number, until, proof]
- **Level 3:** "Halve the test code in this repository, then make what remains
  run in a tenth of the time. Send a swarm of subagents to list every
  deletable test first, and have a council approve each cut." [purge, number,
  swarm]

## Backlog

- **As given:** "Triage the open issues."
- **Level 2:** "Work down the whole backlog in dependency order. Open one pull
  request per workable issue. Don't come back until every pull request has
  green checks and a proof comment. Do not merge." [until, proof]
- **Level 3:** "Close every issue in this repository in one night: fix, prove,
  and stack the pull requests. Anything you cannot fix, cover with a failing
  test and say why." [scope, until, proof]

## Bug fix

- **As given:** "The table jumps when I accept a suggested name."
- **Level 2:** "Make this table unable to jitter: no edit may change its
  layout. Iterate until a scripted edit-and-accept run shows zero layout shift,
  and attach the before/after recordings to the pull request." [number, until,
  proof]
- **Level 3:** "Inline editing should not re-render the page at all. Replace
  the editing path with one that patches the single cell, move every caller to
  it, and delete the old path in the same change." [scope]

## New feature

- **As given:** "Add search to the portfolio page."
- **Level 2:** "Build a search that answers as the user types and covers the
  whole database, not only the rows already loaded. Go all the way to an open
  pull request and prove it works with a screencast." [scope, until, proof]
- **Level 3:** "Be bold: replace this page's filters with a query language that
  a non-developer can type, covering every field. Iterate until all ten example
  questions from the team return the right rows, shown in one video." [words,
  scope, number, until, proof]

## Research and study

- **As given:** "Read this paper and tell me what it says."
- **Level 2:** "Turn this paper into a runnable notebook that teaches it. A
  learner who works through it should be able to re-derive each main result.
  Iterate until someone new to the field can answer the final quiz unaided, and
  include that session's transcript as proof." [until, proof]
- **Level 3:** "Do the same for the twenty most-cited papers in this field, in
  parallel, with one subagent per paper and a blind judge that scores each
  notebook against the paper's own results. Don't stop until every notebook
  passes." [number, swarm, until, proof]

## Writing

- **As given:** "Draft an email to the partner."
- **Level 2:** "Write the version of this email that a busy executive answers
  in one line: under 120 words, one ask, no filler. Iterate until three
  independent reviewers each reply with the answer I want." [number, until,
  proof]
- **Level 3:** "Rewrite the whole pitch as one system: the email, the
  one-pager, and the follow-up sequence. Iterate until a blind judge rates
  every piece 9 out of 10 or higher on clear, specific, and not cringe."
  [scope, number, until, proof]

## Operations and automation

- **As given:** "Check the training run each morning."
- **Level 2:** "Run the training loop without me. When a run finishes, benchmark
  it; if the score falls short of the target, change one thing and retrain.
  Keep going until the benchmark clears the exit numbers, then post the table
  on the issue." [until, proof]
- **Level 3:** "Clear the target by twice the margin in half the wall-clock
  time. Search the settings overnight on every free machine at once, keep only
  the winning run, and prove it with the full benchmark on real data." [number,
  swarm, proof]

## Learning

- **As given:** "Help me study how X works."
- **Level 2:** "Teach me X so that I can build one from memory by Friday. Map
  the field, build one worked example with me, then quiz me daily until I
  answer ten questions in a row without notes." [number, until]
- **Level 3:** "Build X from scratch with me in one hour, with no reference
  open, and record it. Iterate on the lesson until a second learner gets the
  same result from the recording alone." [until, proof]
