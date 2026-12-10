---
name: delusional
description: "Turn a small, careful request into a bigger ask that an agent can still verify, in the style of Theo's video 'Your prompts should feel delusional'. Study what the agent can measure, run, and see in the current project, then raise the ask to that ceiling with a round target number, an end condition to iterate until, proof, wider scope, permission wording, subagent swarms, and purges. Use when someone types /skill:delusional or /delusional, says 'make this delusional', 'go delusional', 'delusional-ify', 'boil the ocean', 'aim higher', or '10x this', or asks how to make a task, prompt, or plan more ambitious."
license: MIT
metadata:
  created_at: "2026-12-10"
---

# Delusional

Take the ask in front of you and make it bigger, as big as the agent can still
verify.

An ask is a request in the user's words. The moves come from Theo's video
"Your prompts should feel delusional" (t3.gg), which expands a tweet by Lauren
Tan: "Your prompts should feel a little delusional." Her examples: make this
100 times faster; delete half the codebase without breaking anything; turn
every bug we have ever fixed into a property test.

## Usage

Invoke the skill with an ask or without one:

```text
/skill:delusional cut the time the test suite takes
/skill:delusional                      (uses the task already in this thread)
/delusional                            (harnesses that list skills as commands)
```

Plain words work too: "make this delusional", "go delusional on this", or
"10x this ask".

- **Without an argument**, use the most recent task in the thread. If the
  thread holds no task, ask for one before doing anything else.
- **Default output:** three rewritten asks, one per level, ready to paste.
- **`fire`:** when the argument starts with `fire`, write the asks, read back
  the Level 2 stop lines in one line, then start Level 2 in this thread.

## Requirements

- The ask, in the thread or as the argument.
- Access to the project that it refers to: its files, its tools, its history.
  Without access, say so, expand the ask with words alone, and mark every
  claim about what the agent can verify as unconfirmed.
- The seven moves listed in Step 4, which are also the scoring scale.

## What It Does

The skill ends with a report of five parts:

1. The ask as given, with its score: the number of moves, out of seven, that it
   already uses.
2. What the agent can verify in this project, and what is missing.
3. One measurement that shows whether the bigger ask was met: its baseline,
   its target, and where the result is recorded.
4. Three rewritten asks: Level 1 (Bold), Level 2 (Delusional), and Level 3
   (Boil the ocean), each with stop lines.
5. The new score, and what would have to be true to go one level higher.

## How It Works

A delusional ask is responsible only when the agent can tell on its own
whether it got there. Theo's prompts work because his agents can run the app,
open it, and measure it. So the ceiling on any ask is what the agent can
verify. Steps 1 to 3 find that ceiling. Steps 4 and 5 raise the ask to it.

### Step 1 — Pin the ask and what it can break

Write the ask in one sentence, in the user's words. Under it, note three
things:

- **The annoyance behind it:** what prompted the ask. An annoyance is often a
  symptom of a design that should go (see the scope move in Step 4).
- **What counts as done today.**
- **The blast radius:** who or what is affected if the result is wrong. Name
  users, production data, money, other people's work, or a release date.

### Step 2 — Study what the agent can verify

Do not guess. Look, but keep it short: about ten commands in total. This
step is read-only. Read files, run the checks, and take the baseline. Do not
start the work and do not prototype the fix; a scratch copy that tries the
solution is already the work. What you cannot learn in that budget goes
under *missing* in the report.

Answer each question below by reading a file or running a command, and keep
the reference (the path, the command) for the report.

| Question | Where to look | Why it matters |
|---|---|---|
| How is work checked? | CI workflows, `Makefile`, `justfile`, `package.json` scripts, `pyproject.toml`. Time the test command. | Fast, reliable checks let the agent iterate without a human. |
| Can the result be seen? | Dev server command, preview URL, simulator, screenshot and video tools, a browser that the agent can drive. | If the agent can open the app, it can chase goals that no test expresses. |
| What real data can it test on? | Fixtures, seed scripts, a local copy of real data, a demo mode. | Real data makes a number meaningful. |
| Has this been tried? | Recent merged pull requests, open issues, earlier sessions on the same goal. | What shipped shows how often asks like this land. What failed shows what to avoid. |
| What levers exist? | Other models, subagents, parallel work, scheduled tasks, installed skills, hours available. | More levers allow a bigger ask. |
| What is truly off-limits? | The user's rules, `AGENTS.md`, production systems, cost ceilings, dates. | These become the stop lines. They do not shrink the goal. |

Then list the **assumed limits**: things the ask treats as fixed that nobody
required, such as a schema, a file layout, a library, or a repository
boundary. Keep them apart from the real limits. Each one is a candidate for
the scope move.

For every gap, the first bigger ask is to build the measure. An agent with no
benchmark gets "build a benchmark for X, then halve X", not "make X faster".

### Step 3 — Find the measure

Pick the one number that a stranger could check: run time, bundle size,
kilobytes loaded, test count, issues with green pull requests, dollars per
month, a score from a judge.

- Record the baseline now if you can measure it. When you cannot, the
  baseline becomes the first task in the new ask.
- Set the target with the number move (Step 4).
- Say where the result will be recorded: a benchmark output file, a
  before/after table in the pull request, a screencast, a proof comment.

### Step 4 — Raise the ask with the seven moves

An ask is not delusional until the first three moves are all present. The
other four multiply them.

| Move | What it changes | Words to write | Example |
|---|---|---|---|
| **1. Number** | "Better" becomes a target. Pick a round number that seems out of reach. If the number seems comfortable, double it. | "Cut it by 80%." "Ten times faster." "Under 300 KB." | "Reduce what a thread loads" becomes "Cut the data a thread loads by 80%: under 300 KB to open any thread." |
| **2. Until** | Check-ins become an end condition. | "Iterate until every case is under the target." "Don't come back until the pull request is open, green, and the proof is posted." | "Look into slow startup" becomes "Keep going until a cold reopen takes under one second on every device." |
| **3. Proof** | The run ends on evidence, not on a claim. | "Prove it with before/after numbers on real data." "Show me a screencast of it working." "Post the proof on the pull request." | For judged work: "Iterate until every judge scores it 9 out of 10 or higher on clear, tasteful, and not cringe." |
| **4. Scope** | A patch becomes a change that removes its cause. When a small thing breaks, ask whether it should exist at all. | "Don't work around it. Remove it and every caller." "We can do our own thing here." | A stepper that drifts becomes "A progress step that can drift should not exist. Replace the whole stepper with one that cannot." |
| **5. Words** | Permission. Agents hold back unless told. | "Be bold." "Try crazier things." "Don't be scared of boiling the ocean." "If you don't like what's there, throw it away and start your own." | "Be bold here. We can build our own version, and nothing is off the table except the stop lines." |
| **6. Swarm** | The agent maps the whole opportunity, not one instance. | "Send a swarm of subagents to find as many X as possible." "Bring in a council to approve each cut." "If you tap out, say so, and another model continues from your benchmark." | "Send ten subagents to list every duplicated helper, then delete them all in one pull request." |
| **7. Purge** | Deletion becomes the goal. | "Delete every test that isn't giving a clear signal." "Purge. Nothing stays because it was hard to write." | "Flaky tests" becomes "Purge every test that gives no clear signal, and halve the time the suite takes." |

Use the moves that fit the task. A research ask takes Number, Until, Proof,
and often Swarm. A cleanup takes Purge, Number, and Proof. A design task takes
Proof with a judge's score.

When the harness has a command that keeps a model working until a condition
holds, wrap the Level 2 ask in it.

### Step 5 — Keep the guardrails and move them into the ask

Delusion is about the size of the goal. It is not about removing the brakes.

- Each real limit from Step 2 becomes a **stop line** in the ask: "Work on
  a branch. Do not merge. Do not write to production."
- Replace check-ins with stop conditions. Write "Stop only if a trade-off is
  real; show me the numbers", not "Ask me before each step".
- Say that an exploratory result counts: "A large pull request that proves the
  number is reachable is a success. Carve its wins into small pull requests
  afterwards."
- Keep one lucid question: "How insane is this? Push back if the trade-off is
  real." Theo calls this being lucidly delusional. He asks it before almost
  every big ask, and he cuts scope when the answer is real.
- Start where failure is cheap: tests, docs, a throwaway branch. Lean in
  after it works.

### Step 6 — Write the three asks and score them

- **Level 1, Bold.** The same scope, plus a number, an end condition, and
  proof.
- **Level 2, Delusional.** Level 1 plus one or two multipliers: wider scope, a
  swarm, or permission words. This is the default.
- **Level 3, Boil the ocean.** Remove an assumed limit from Step 2, or set the
  number at ten times Level 1.

Write each ask as one paragraph in the user's voice. State the target, the
end condition, the proof, and the stop lines. Leave hedges out of the ask:
"if possible", "maybe", and "when you have time" belong in the lucid question.

Score each ask by counting its moves, 0 to 7. An ask without Number, Until,
and Proof is only longer, not delusional.

Report in this shape:

```text
Ask as given: "…"
Score: 2 of 7 moves (no number, no end condition, no proof).

What the agent can verify:
- Fast checks: pytest, 41 s (ran: `time pytest -q`)
- Can see the result: dev server on :3000; screenshots available
- Real data: seed script in `scripts/seed.py`
- History: 12 of 14 pull requests merged here in the last month
Missing: no benchmark for load time.

Measure: kilobytes loaded to open a thread
Baseline: 520 KB (largest of seven real threads)
Target: under 300 KB, an 80% cut in total
Recorded in: a before/after table in the pull request

Level 1, Bold:
> …

Level 2, Delusional (default):
> …

Level 3, Boil the ocean:
> …

Stop lines: branch only, no merge, no production writes.
New score: 6 of 7 moves.
One level higher would need: a copy of the production database to test on.

Reply with a level to use, or "fire" to start Level 2 now.
```

### Step 7 — Hand back or fire

By default, show the report and stop. The user picks a level.

With `fire`, read back the Level 2 stop lines in one line, then start Level 2
in this thread. Do not fire a Level 3 ask. Hand it back for a human decision.

## Rules

- Keep every stop line the user set elsewhere: `AGENTS.md`, a repository rule
  such as "no merge", or a scheduled task's limits.
- Do not inflate an ask with adjectives. A delusional ask is specific: a
  number, an end condition, and proof.
- Keep the user's words. Do not translate the ask into plan language.
- When the agent cannot verify the goal and cannot build the measure, say so.
  That ask should stay small.
- Cite the file or command behind every claim about what the agent can verify.

## When not to go delusional

Keep the action small and put the delusion into the analysis when a mistake
cannot be undone: production data, payments, sign-in and permissions, other
people's data, a public interface that other people depend on, a release day.
For those, the bigger ask is a bigger measurement and a bigger plan, run on a
copy.

## Related skills

- `prove-work-done`: the proof that a delusional ask demands.
- `stacked-pr-decomposition`: carve the wins out of an exploratory pull
  request.
- `no-shims`: the scope move for a rename or a replacement.
- `issue-pr-triage`: the backlog version of the until move.
- `codebase-study-parallel-reporters`: the swarm for an unfamiliar codebase.

More before/after pairs by task type are in
[references/escalation-examples.md](references/escalation-examples.md). Read it
when the ask does not resemble the examples in Step 4.
