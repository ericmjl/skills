# `glossary.md` in public agent skills: survey and extraction

Date: 2026-11-30 · Branch: `t3/research-glossary-md-practices`

## Answer

Public skills give a glossary file one of four jobs. They fix a project's
vocabulary, they keep translation or speech output consistent, they teach, and
they keep a knowledge base navigable. The most-copied source is
[`mattpocock/skills`](https://github.com/mattpocock/skills) (336k stars). Its
`domain-modeling` skill defines a format that dozens of other skills copy.

Six extractions fit the way this repo and its owner work. They are ranked in
[section 7](#7-what-to-extract-for-this-repo). The two strongest are:

1. **Route each correction by kind.** A correction that changes behavior goes
   to `AGENTS.md`. A statement that defines a term goes to a glossary. A
   trade-off goes to the handoff. Today only the first route exists.
2. **Mark every agent-written entry unverified.** `lexicon.json` already does
   this for pronunciations. Upstream, the most-reported failure is an
   agent-authored glossary "full of confident claims that later sessions treat
   as true."

The gap is not a large dictionary of skill terms. A scan of the 57 skills found
few terms that more than one skill defines. The gap is that project names such
as `brain42` and "the vault" recur as inline context inside behavioral rules in
`~/.agent-improvement/rules.yaml`, and no file holds their definitions.

## 1. Method and limits

- **Search.** GitHub code search through `gh`, query `glossary.md
  filename:SKILL.md`, sorted by best match. No general web-search tool was
  available, so GitHub is the only source.
- **Counts.** GitHub reports 24,288 matching files. That number is inflated: a
  quoted phrase search returns the same count, so the engine does not treat
  `glossary.md` as an exact phrase. The search API returns at most 1,000
  results. Those gave 839 unique (repo, file) pairs across 714 repos.
- **Reading.** 452 distinct skill names appear outside the `mattpocock` family.
  I read about 30 of the most original skills in full, every glossary line in
  the 44 files of `mattpocock/skills` that mention one, and the matching text
  fragment of all 839 hits.
- **Not covered.** Results ranked below 1,000, and any skill that names the
  file differently (`glossary.json`, `TRANSLATION-GLOSSARY.md`, `terms.md`).
- **Languages.** Hits came in at least 15 languages. The convention is not
  English-only.

To regenerate the hit list:

```bash
gh api -X GET search/code -f q='"glossary.md" filename:SKILL.md' \
  -f per_page=100 -H "Accept: application/vnd.github.text-match+json" \
  --paginate --slurp > hits.json
```

Rate limit is 10 search requests per minute.

## 2. The landscape

### 2.1 Most-copied skills

Count = distinct repos that carry the skill in the 839 hits.

| Repos | Skill | What it does with the glossary |
|------:|---|---|
| 42 | `domain-modeling` | Writes and sharpens `GLOSSARY.md` during a session |
| 32 | `triage` | Sharpens terms while grilling an issue |
| 32 | `improve-codebase-architecture` | Reads the glossary, adds terms for new modules |
| 32 | `diagnosing-bugs` | One line: read `GLOSSARY.md` while exploring |
| 25 | `wait-what` | Re-pitches an explanation in glossary terms |
| 24 | `tdd` | Test names use glossary vocabulary |
| 23 | `pr` | PR body uses glossary vocabulary |
| 19 | `setup-matt-pocock-skills` | Records where the glossary and ADRs live |
| 17 | `writing-great-skills` | Defines its own bold terms in `GLOSSARY.md` |
| 7 | `audit-prep-assistant` | Generates `GLOSSARY.md` with other docs |
| 5 | `glossary-creation` | Creates `docs/glossary.md` from other docs |

The first eight rows are all from `mattpocock/skills`. `writing-great-skills` is
the older name of its `writing-for-agents` skill.

### 2.2 Families

| Family | Job of the glossary | Representative skills |
|---|---|---|
| Domain language | Pick one word per concept; list rejected synonyms | `domain-modeling`, `term-alignment`, `ddd` |
| Source distillation | Index every term in a book or standard | `book-to-skill`, `jgs-se-knowledge-packs` |
| Translation | Map source term to target term | `epub-translator`, `generate-traditional-chinese-web-content` |
| Speech repair | Map what the transcriber wrote to what was meant | `stt-repair` |
| Spec-driven development | Hold domain terms next to the spec | `prd`, `openspec-propose`, `ywc-spec-validate` |
| Project memory | Decode names, acronyms, nicknames | `harshit-works`, `vault-memory`, `bootstrap-context` |
| Knowledge-base routing | One of five fixed destinations for a note | `kb-re-structure`, `debugging` |
| Review and lint | Treat the glossary as the authority for usage | `architecture-overview`, `research-glossary-sync` |
| Teaching | Record terms the learner has mastered | `teach`, `notes-writing`, `mentor` |
| Skill reference | Bundle a glossary under `references/` | `fhir-skill`, `kb`, `core-data-expert` |
| Synced term blocks | Inject each skill's terms from one source | VLSIT skills, `clinical-note` |

## 3. The reference design: `mattpocock/skills`

This family sets the format most other skills copy.

### 3.1 Format

From [`GLOSSARY-FORMAT.md`](https://github.com/mattpocock/skills/blob/main/skills/engineering/domain-modeling/GLOSSARY-FORMAT.md):

```md
# {Context Name}

{One or two sentences on what this context is.}

## Language

**Order**:
{A one or two sentence description of the term}
_Avoid_: Purchase, transaction

**Invoice**:
A request for payment for an **Order**, sent to its **Customer** after delivery.
_Avoid_: Bill, payment request
```

Rules that come with it:

- **Be opinionated.** Pick one word. List the others under `_Avoid_`.
- **Keep definitions to one or two sentences.** Say what the term is.
- **Bold other glossary terms** inside a definition.
- **Include only terms specific to this project.** General programming concepts
  do not belong.
- **The file is "a glossary and nothing else."** No implementation detail, no
  spec, no scratch pad.

### 3.2 Lifecycle rules

- **Create lazily.** The file appears when the first term is settled
  ([SKILL.md](https://github.com/mattpocock/skills/blob/main/skills/engineering/domain-modeling/SKILL.md)).
- **Update inline.** Write a term the moment it is settled. Do not batch. "A
  glossary written at the end is a summary of a session."
- **Active versus passive.** Any skill may *read* the glossary. That is a
  one-line habit. Only `domain-modeling` *changes* it, by challenging a fuzzy
  term or an overloaded word.
- **Soft versus hard dependency.** A soft dependency gets one vague line
  ("read the project's domain glossary if it exists"). A hard dependency gets
  an explicit pointer. The split keeps consumer skills short
  ([ADR 0001](https://github.com/mattpocock/skills/blob/main/.agents/adr/0001-explicit-setup-pointer-only-for-hard-dependencies.md)).
- **One owner per file.** Drift audits skip `GLOSSARY.md` because another skill
  owns it (seen in `lbruton/HexTrackr` `context-drift`).
- **Pointer file.** `setup-matt-pocock-skills` writes `docs/agents/domain.md`.
  It tells every skill where the glossary lives and how to use its vocabulary.
  If a concept is missing from the glossary, that absence is a signal: either
  you invented language the project does not use, or there is a real gap.

### 3.3 Reported failure modes

From [`docs/engineering/domain-modeling.md`](https://github.com/mattpocock/skills/blob/main/docs/engineering/domain-modeling.md):

- **The file turns into a running spec.** This is "the most-reported problem
  with the skill, across several models." Models treat "write to
  `GLOSSARY.md`" as permission to store every answer.
- **Size is a symptom.** A 1,000-line glossary took in decisions. The fix is to
  cut it, not to split it. "Splitting a bloated file gives you several bloated
  files."
- **Incidental use is too slow on an existing repo.** Building a glossary for
  a repo without one needs an explicit interview. One user answered more than
  50 questions.
- **An unreviewed, agent-authored glossary is worse than none.** It "fills with
  confident claims that later sessions treat as true."
- **It does not always earn its keep.** "On a one-day build, skip it."
- **Automatic invocation is weak.** Models often load the interview skill and
  skip the glossary skill, so users invoke it by name.

Success signals: the file changes during the conversation, it gets shorter as
often as it gets longer, and each new entry names the words it gives up.

### 3.4 A skill set can carry its own glossary

The repository root of `mattpocock/skills` holds a `GLOSSARY.md` that defines
the bold terms its skills use (`Issue tracker`, `Decision ticket`, `Triage
role`). Each skill says only: "**Bold terms** are defined in `GLOSSARY.md`."
`writing-for-agents` explains why. Definitions are *disclosed reference*: they
sit outside the always-loaded file, behind a pointer that fires only when a
reader needs them.

## 4. Source notes

Each entry lists the rules worth keeping. Links go to the skill file I read.

### 4.1 Skills that manage the glossary

**[`glossary` for academics](https://github.com/aspi6246/Claude-Code-Skills-for-Academics/blob/HEAD/glossary/SKILL.md)**
(aspi6246). A per-project `GLOSSARY.md` with three sections: Command-Phrases,
Definitions, Abbreviations.

- **Inclusion bar.** A term must be all four: durable, non-obvious, recurring,
  project-specific. "When in doubt, leave it out."
- **One line per entry.** Bold headword, em dash, a gloss under about 12
  words. "If it needs a paragraph, it belongs in README/CLAUDE.md."
- **Adaptive loading.** Command-phrases load in full at session start because
  they are behavioral. Definitions load as a headword list only. The full line
  is read on demand by search. A file under about 25 entries loads whole.
- **Capture is offer-only.** Offer in one line when the user defines a term in
  passing. Never add without a yes. Never read the entry back.
- **Size flags.** Flag for pruning at about 50 entries or 15 command-phrases.
- **Do not editorialize.** "It's the user's dictionary."

**[`research-glossary-sync`](https://github.com/mtrense/skills/blob/HEAD/research/skills/research-glossary-sync/SKILL.md)**
(mtrense). Reconciles a glossary against content after each phase.

- Each term ends in one of four states: new, matches, refinement,
  illustrates only.
- Remove a term only when every source lists it as unused. "When in doubt,
  keep. Losing a definition is more costly than carrying a dead one."
- "Do NOT invent definitions." Each one must trace to a source.
- Report added, updated, removed, and the judgment calls.

**[`term-alignment`](https://github.com/pmbaumgartner/personal-skills/blob/HEAD/skills/term-alignment/SKILL.md)**
(pmbaumgartner). Reviews project vocabulary and renames by worksheet.

- If a glossary exists, "it is the authority." Usage that contradicts it is
  drift.
- If none exists, do not create one unless the user opts in.
- Decisions are split into "Needs your call" and "Routine". Each is
  pre-checked with a recommendation.
- If the glossary exists but `AGENTS.md` does not mention it, suggest a line
  that tells agents to use its terms and flag conflicts.

**[`book-to-skill`](https://github.com/virgiliojr94/book-to-skill)** (39k
stars). Distills a book into `SKILL.md`, `chapters/`, `glossary.md`,
`patterns.md`, `cheatsheet.md`.

- Glossary holds the words, patterns hold the techniques, the cheatsheet holds
  the author's judgment. "Anyone can grep the glossary for a term."
- Format: `**Term** — definition (Ch N)`. The chapter number is a provenance
  pointer. Budget: 1,500 tokens.
- On update, merge and alphabetize. A repeated term gains a second chapter
  reference: `(Ch 4, Ch 13)`.
- The same three supporting files appear in 21 packs from
  `jgsystemsconsulting/jgs-se-knowledge-packs`. Some add a routing line:
  "For a term use `glossary.md`; for a decision rule use `cheatsheet.md`."

**[`kb-re-structure`](https://github.com/Navdeepgambhir9023/nav/blob/HEAD/skills/kb-re-structure/SKILL.md)**
(Navdeepgambhir9023). Sorts dumped notes into five files: `product.md`,
`architecture.md`, `rules.md`, `glossary.md`, `decisions.md`.

- Routing by mention type. "Must, never, rule, policy" goes to `rules.md`.
  "Terminology, definitions, X means Y, acronyms" goes to `glossary.md`.
  "We chose X because, rejected Y" goes to `decisions.md`.
- Never overwrite curated content. Mark each import with date and source.

### 4.2 Skills that consume a glossary

**[`stt-repair`](https://github.com/JaimeJunr/claude-code-communication-skills/blob/HEAD/plugins/stt-repair/skills/stt-repair/SKILL.md)**
(JaimeJunr). Repairs speech-to-text input.

- A hearing glossary: "each row maps what the transcriber wrote to what was
  meant." Look in the project first, then in the user's home directory.
- Read the glossary only when a suspect span appears. Never invent a name.
- After a confirmed repair, offer one ready row. Write it only if the user
  agrees.

**[`harshit-works`](https://github.com/hrshtdotme/skills/blob/HEAD/skills/harshit-works/SKILL.md)**
(hrshtdotme). A personal working agreement.

- "The first time a technical term comes up, define it in one plain sentence
  and use it. When the user describes something that has a standard name, tell
  them the name."
- New terms go to `~/growth/glossary.md` with a status: `new`, `read`,
  `using`.
- The end-of-session log includes "new terms".

**[`bootstrap-context`](https://github.com/barathrajd/dropdock/blob/HEAD/.claude/skills/bootstrap-context/SKILL.md)**
(barathrajd). Creates two standing files by interview: `AGENTS.md` for behavior
and `GLOSSARY.md` for "the nouns this project uses that an outsider would
misread."

- Format: a `Term | Means` table, one row per term.
- Rebuttal to "the terms are obvious": "Obvious to you. The agent mis-maps
  your domain nouns constantly."
- Red flag: "long essays instead of one-line definitions."

**[`interview-me`](https://github.com/Thisisjuke/skills/blob/HEAD/common/interview-me/SKILL.md)**
(Thisisjuke). Clarifies an unclear request.

- Front matter declares the use: `uses-glossary: "true"`.
- "Consult every applicable `GLOSSARY.md` from the root toward the relevant
  package."
- An interview does not authorize a file change. Get approval before a called
  skill updates a glossary.

**[`explain-plainly`](https://github.com/aethrox/doctrine/blob/HEAD/skills/explain-plainly/SKILL.md)**
(aethrox). A scope guard.

- "If no such convention exists, do not invent `GLOSSARY.md`." Explain the term
  inline instead.

**[`architecture-overview`](https://github.com/chris-prener/dev-kit/blob/HEAD/dev-kit/skills/architecture-overview/SKILL.md)**
(chris-prener). Audits a doc against the glossary.

- Blocking check: every "key abstraction" links to a real glossary anchor.
- The contract runs in both directions. One skill enforces doc to glossary,
  another enforces glossary to doc.

**[`update-docs-from-pr`](https://github.com/sensible-hq/sensible-docs/blob/HEAD/.claude/skills/update-docs-from-pr/SKILL.md)**
(sensible-hq). Updates docs from a code change.

- The `_Avoid_` terms feed a Vale rule named `Sensible.Terminology`. The
  glossary becomes a linter config.
- Terms that depend on context still need a human read.

**[`teach`](https://github.com/mattpocock/skills/blob/main/skills/productivity/teach/GLOSSARY-FORMAT.md)**
(mattpocock). A learning workspace.

- "Add a term only when the user understands it." Compressing a concept into a
  definition is evidence of understanding.
- "Revise as understanding deepens. Update in place."
- Learning records must not repeat what the glossary already says tersely.

**[`notes-writing`](https://github.com/cheyuriy/codelabgen/blob/HEAD/skills/notes-writing/SKILL.md)**
(cheyuriy). A course with hover tooltips.

- A command adds each term: `codelabgen glossary add "<term>" --definition
  "…" --alias "<inflected form>" --lesson <id>`.
- Link the first use of each term. Do not redefine a term an earlier lesson
  introduced.
- "Never use an everyday word as a term." Tooltips attach to every occurrence.

**[`epub-translator`](https://github.com/galkin/skills/blob/HEAD/skills/epub-translator/SKILL.md)**
(galkin). Three files with separate jobs.

- `series/glossary.md` holds terminology only: source term to target term.
- `series/style-guide.md` holds decisions for the target language.
- `series/translation-log.md` holds history and source inconsistencies.

**VLSIT skills**
([example](https://github.com/nguyenquanicd/VLSIT_ASIC_SOC_AI_SKILLS/blob/HEAD/.dsh/skills/vlsit-wavedrom-waveform/SKILL.md)).
Each `SKILL.md` carries a block between `VLSIT_TERMINOLOGY_START` and
`VLSIT_TERMINOLOGY_END` markers. A script fills the block with the terms that
skill needs, from one central `vlsit_glossary.md`. The rule for generated
prose: "expand abbreviations on first use."

### 4.3 Rules seen in passing

These came from text fragments of skills I did not open.

- "Use one word for one meaning, and use it every time. Do not change words for
  variety." (`theaisocietyasu/sparky` `technical-writing`)
- "One word per idea, in the code, the comments and the docs. Renames happen
  as you touch a file, never in mass." (`indexus/core` `indexus-simplify`)
- "A glossary that the code uses verbatim." (`hung-phan/system-skills` `ddd`)
- "Orphaned glossary term: defined in `glossary.md`, not used in any other
  file." (`mattnigh/skills_collection` `memory-keeper`)
- "AL-01, error, `glossary.md:12`, term X maps to missing table Y."
  (`jannosiilbek` `ddd-align`. Entries carry a mapping that a tool can check.)
- "Local rules first: look in the repo root for `AGENTS.md`, `CLAUDE.md`,
  `CONTRIBUTING.md`, and `GLOSSARY.md`. Use the exact term of the glossary
  for each concept." (`adhamhaithameid/write-skills` `write-issue`)
- "The glossary is `sales/glossary.md`, created when the first term is added."
  Table format `| Term | Meaning | Example |`, one group per topic.
  (`CarlosLeonCode/clc-copilot-brain`)

## 5. Where sources agree

1. **One word per concept.** List the synonyms to avoid.
2. **Short entries.** One or two sentences. Say what the term is.
3. **Only terms a newcomer would misread.** General knowledge does not belong.
4. **The glossary holds terms only.** Rules, decisions, and history live in
  sibling files.
5. **Create it lazily.** The first settled term creates the file.
6. **A human approves each entry.** Agents offer rows. They do not add on their
   own.
7. **Consumers use a one-line pointer.** No section, no copied rules.
8. **Review for drift.** The glossary is the authority. Remove dead terms
  carefully.

## 6. Where sources disagree

| Question | Position A | Position B |
|---|---|---|
| Where | Repo root, one per project (mattpocock, academics) | Under `docs/`, `references/`, or a memory folder |
| Case | `GLOSSARY.md` (mattpocock family) | `glossary.md` (book-to-skill family) |
| Shape | Bold term, definition, `_Avoid_` | Table, or one bullet per term |
| Who may create it | Any skill, lazily | Only an explicit request |
| Agent may write | Inline, as terms settle | Offer only, after a yes |
| Machine checks | None | Lint rule, anchor audit, CLI |

The case choice has one practical edge. "Every skill in the [mattpocock] set
looks for `GLOSSARY.md`," so the uppercase name works with skills that many
agents already have installed.

## 7. What to extract for this repo

The table maps each existing piece to the extraction that fits it. Items are
ranked by fit times value.

Status (2026-11-30): item 1 is implemented, in `agents-md-improver` and in
the global `self-improving-agent`. Items 2 to 7 are open.

| # | Existing piece | Extraction | Main sources |
|---|---|---|---|
| 1 | `agents-md-improver`, `self-improving-agent` | Route each correction by kind: behavior, term, or decision | `kb-re-structure`, `domain-modeling` |
| 2 | `lexicon.json` `verified` flag | Mark every agent-written glossary entry unverified | `lexicon.json`, `domain-modeling.md` |
| 3 | Nothing today | A personal decoder ring for people, projects, tools, nicknames | `harshit-works`, `stt-repair`, `bootstrap-context` |
| 4 | `writing`, `handoff`, `codebase-study-parallel-reporters`, `skill-creator` | Add a one-line habit to each consumer | mattpocock soft dependencies |
| 5 | `plaud-ingestion`, `explainer-video` | Test a hearing glossary for names that speech engines get wrong | `stt-repair` |
| 6 | This repo's root | A `GLOSSARY.md` for the skills library, created lazily | mattpocock root glossary, `writing-for-agents` |
| 7 | `scripts/check-pronunciation-lexicon.sh` | A check script, once a file exists to check | `architecture-overview`, Vale rule |

### 7.1 Route each correction by kind

`agents-md-improver` already turns a correction into an `AGENTS.md` proposal,
and it already asks for confirmation first. Add a second destination.

- **Behavior** ("always run the tests first") goes to `AGENTS.md`, as today.
- **Term** ("brain42 is the food log app", "we call that a beat") goes to a
  glossary.
- **Trade-off** ("we chose X over Y because Z") goes to the handoff's
  `Decisions & Rationale` section.

The description of `self-improving-agent` lists three silent checks after
each message, and all three end in `improve.py observe`. A fourth fits, with
a different action: "did the user define a term, or use a project name I
cannot look up?"

The evidence bar differs by kind, and that difference matters here.
`self-improving-agent` states "a rule said once is NOT a rule" and waits for a
second occurrence. A definition stated once is settled. "X means Y" needs no
repetition. It needs only the user's yes.

Today `~/.agent-improvement/rules.yaml` holds 127 behavioral rules and no
definitions. 29 of those rules mention a project-specific name: `brain42` in 11
rules, `MOC` in 11, "Food Journal" in 8, HEY in 6, the vault in 6. A glossary
gives those names a home. A rule can then use the name without explaining it.

### 7.2 Mark agent-written entries unverified

`skills/explainer-video/lexicon.json` has 54 entries. One is `verified: true`.
`explainer-video/SKILL.md` says of the rest: "Treat unverified readings as
guesses until someone listens." That convention is the fix for the failure
upstream reports most. Apply it to meaning as well as pronunciation.

Two open choices:

- **Marker.** A line per entry (`_Status_: unverified, agent-inferred
  2026-11-30`), or a separate `## Unverified` section that entries leave when
  confirmed. A section is simpler to scan. A line survives sorting.
- **Display.** Whether unverified entries sit beside verified ones. `teach`
  keeps one file and revises in place. `harshit-works` keeps a status on each
  entry.

### 7.3 A personal decoder ring

Several upstream skills keep one file for "acronyms, terms, nicknames,
codenames" (`GillySpace27/research-vault-plugin` `vault-memory`). The
two-tier model in `vamseeachanta/workspace-hub` `what-goes-where` puts the top
30 terms in the hot cache and the full list in the glossary.

- **Content.** People, projects, companies, tools, nicknames, abbreviations,
  and command-phrases.
- **Bar.** Borrow the four-part bar from the academics skill: durable,
  non-obvious, recurring, specific to your world.
- **Load.** Headword list at session start, full line on demand. The file must
  not grow the context window.
- **Command-phrases** are behavioral. Keep them few, and load them in full.

### 7.4 One-line habits in consumers

Each addition is one sentence. None is a new section.

- **`writing`** (router): "Use one word for one meaning. Where a glossary
  exists, use its term and not a synonym." `perfect-docs` lists "a synonym
  where the glossary has a term" as a style defect.
- **`handoff`**: add "New terms" to the session log, beside open questions.
  Terms surfaced in a session then reach the glossary.
- **`codebase-study-parallel-reporters`**: make vocabulary one orthogonal
  concern for one read-only reporter. `binithb/saiga-cart` `add-sibling` does
  this in one line: "note key domain nouns that may belong in `GLOSSARY.md`."
- **`skill-creator`**: when two skills need the same defined word, define it
  once and point to it. This is Part 3 reference in the three-part
  architecture, not a new core rule.

### 7.5 A hearing glossary for speech input

`plaud-ingestion` has no step for names that the transcriber misheard.
`stt-repair` shows the shape: what was written, what was meant, checked by
sound rather than spelling.

The pronunciation lexicon is the same list seen from the other side. A term
that text-to-speech mispronounces is often a proper noun, and proper nouns
are what speech-to-text tends to mishear. That is a hypothesis to test, not a
finding.

Measure before building. Search existing Plaud notes for a few known names and
count the misspellings. If the count is near zero, skip this item.

### 7.6 A `GLOSSARY.md` for this repo, created lazily

The mattpocock root glossary shows the pattern: one file defines the bold
terms that several skills use, and each skill points to it.

Be aware of the size of the prize. A scan of all 57 `SKILL.md` files found few
terms defined in more than one skill. Terms that several skills *use* include
`pass` (26 skills), `canonical` (15), `beat` (14), `handoff` (4), `reporter`
(3), then `router`, `lexicon`, and `evidence-tagged` (2 each). That list is
machine-derived and unverified.

Wait for the second skill that needs the same definition. Then create the
file.

### 7.7 A check script, once there is something to check

`scripts/check-pronunciation-lexicon.sh` is 54 lines. A glossary check can
match that size. Two checks are enough to start:

1. No alias appears under `_Avoid_` in one entry and as a headword in another.
2. Every pointer of the form "defined in `GLOSSARY.md`" resolves to an entry.

A later check can do what Vale does: flag an `_Avoid_` word that appears in
`SKILL.md` prose.

### 7.8 Optional: per-skill `references/glossary.md`

Many skills bundle a glossary and route to it from a table: "You want a term
defined, read `references/glossary.md`" (`fhir-rust/fhir-rust` `fhir-skill`).
Candidates here are the skills with the densest jargon:
`data-visualization-master`, `marimo-notebook-patterns`, `expenses-cli`. Add
one only when `SKILL.md` cannot carry the terms under its rule budget.

## 8. What not to adopt

- **`GLOSSARY-MAP.md` and per-context glossaries.** The multi-context machinery
  solves a problem this repo does not have.
- **A full `domain-modeling` interview skill.** The routing rule in 7.1 gets
  most of the value without a new workflow.
- **Glossaries extracted without review.** `book-to-skill` and
  `research-glossary-sync` generate entries from text. That conflicts with the
  `verified` convention unless every generated row starts unverified.
- **Definitions in `rules.yaml` or `AGENTS.md`.** A rule is behavior with a
  repetition bar. A definition is reference, settled once. Keep the stores
  separate and let a rule point to a term.
- **One file for meaning and pronunciation.** `lexicon.json` stays
  machine-only. A glossary holds meaning only. "It is a glossary and nothing
  else."

## 9. Open questions

1. **Where does the personal glossary live?** Candidates: beside the global
   `AGENTS.md`, in the Obsidian vault, or in mempalace.
2. **Invoked how?** A small `glossary` skill with trigger phrases ("add to
   glossary", "what does X mean") lets a model fire it. `AGENTS.md` lines work
   only when the user remembers.
3. **File name.** `GLOSSARY.md` matches the mattpocock family, which many
   installed skills look for. `glossary.md` matches `book-to-skill`.
4. **Unverified entries.** In the same file with a marker, or in a separate
   section?
5. **Scope of the first file.** The skills repo, the personal decoder ring, or
   both?

## Sources read in full

- `mattpocock/skills`: `GLOSSARY.md`, `domain-modeling` (`SKILL.md`,
  `GLOSSARY-FORMAT.md`), `setup-matt-pocock-skills/domain.md`, `teach`
  (`SKILL.md`, `GLOSSARY-FORMAT.md`), `writing-for-agents`, `perfect-docs/style.md`,
  `docs/engineering/domain-modeling.md`, and every glossary line in 22 other files.
- `AaronAbuUsama/code-factory` `writing-great-skills` and its `GLOSSARY.md`.
- `virgiliojr94/book-to-skill` `SKILL.md` (Step 8 and the update merge).
- `aspi6246/Claude-Code-Skills-for-Academics` `glossary`.
- `mtrense/skills` `research-glossary-sync`.
- `pmbaumgartner/personal-skills` `term-alignment`.
- `JaimeJunr/claude-code-communication-skills` `stt-repair`.
- `hrshtdotme/skills` `harshit-works`.
- `barathrajd/dropdock` `bootstrap-context`.
- `Thisisjuke/skills` `interview-me`.
- `aethrox/doctrine` `explain-plainly`.
- `chris-prener/dev-kit` `architecture-overview`.
- `sensible-hq/sensible-docs` `update-docs-from-pr`.
- `Navdeepgambhir9023/nav` `kb-re-structure`.
- `cheyuriy/codelabgen` `notes-writing`.
- `galkin/skills` `epub-translator`.
- `dikamilo/dx-workflow` `dx-standards-update`.
- `CarlosLeonCode/clc-copilot-brain` `script`.
- `gregbell/unlab` `manual-write`.
- `jrodrigopuca/skills` `create-glossary`.
- `GenerativeAgents/training-claude-code-example` `glossary-creation`.
- `nguyenquanicd/VLSIT_ASIC_SOC_AI_SKILLS` `vlsit-wavedrom-waveform`.
- `lbruton/HexTrackr` `context-drift`, `yakushou730/Articles`
  `generate-traditional-chinese-web-content`, `vamseeachanta/workspace-hub`
  `what-goes-where` (glossary sections).
