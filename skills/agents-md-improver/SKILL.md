---
name: agents-md-improver
description: Proposes updates to AGENTS.md and the repo glossary so repo-local agent instructions stay accurate, non-contradictory, and consolidated. Use when the user corrects the agent (e.g. do not do X, always do Y, from now on, remember this), defines a project term (X means Y, we call it X, add it to the glossary), asks what a project-specific term means, asks to edit or sync AGENTS.md, CLAUDE.md, .claude/CLAUDE.md, or GEMINI.md, wants one canonical instruction file or to deduplicate agent docs, or flags conflicting or outdated repository agent rules.
license: MIT
---

# AGENTS.md improver

This skill helps keep repository instructions accurate and consistent. When a user corrects the coding agent's behavior, treat it as a potential update to the repo's instruction files and propose a clean, integrated edit to `AGENTS.md`. When a user defines a term, propose an entry in a `GLOSSARY.md` at the repo root instead.

## Usage

Use this skill anytime the user:

- Corrects the agent ("don't do X", "do Y instead", "from now on...", "remember to...", "add a rule that...").
- Defines a project term ("X means Y", "we call that X", "not X, it's Y", "add X to the glossary"), or asks what a project-specific term means.
- Asks to update instruction files like `AGENTS.md`, `CLAUDE.md`, `.claude/CLAUDE.md`, or `GEMINI.md`, or to align or consolidate those files.
- Notices contradictions, duplication, or drift between repository instruction files.

## Requirements

- Repo-local file access to read and edit `AGENTS.md` and `GLOSSARY.md`.
- If present in the repo, read access to `CLAUDE.md` and/or `.claude/CLAUDE.md`.

## What It Does

- Routes each statement by kind. A correction to behavior becomes an `AGENTS.md` patch. A definition of a term becomes a `GLOSSARY.md` entry.
- Proposes a patch to incorporate the user's correction into `AGENTS.md` seamlessly.
- Looks for contradictions and resolves them in the proposal (or asks for clarification when needed).
- If repo-local `CLAUDE.md` or `.claude/CLAUDE.md` exists, proposes consolidating instructions into `AGENTS.md`, then offers follow-up options to delete, symlink, or stub those files.

## How It Works

### Scope

This skill is repo-specific.

- Only consider repo-local instruction files:
  - `AGENTS.md`
  - `GLOSSARY.md` (repo root)
  - `CLAUDE.md` (repo root)
  - `.claude/CLAUDE.md`
  - `GEMINI.md` (repo root and/or repo subdirectories if present)
- A glossary the repo already keeps under another name or under `docs/` counts as `GLOSSARY.md`. Use that file instead of starting a second one.
- Ignore system-wide instructions and files under the user's home directory (for example `~/.claude/`, `~/.gemini/`, `~/.config/`, etc.).

### Route each statement by kind

| The user's statement | Kind | Goes to | Evidence needed |
| --- | --- | --- | --- |
| "Always run the tests first", "stop committing generated files" | Behavior | `AGENTS.md` | One clear correction |
| "brain42 is the food log app", "we call that a beat", "not X, it's Y" | Term | `GLOSSARY.md` | One clear statement |
| "We chose X over Y because Z" | Trade-off | The `handoff` skill, or an ADR | Not recorded by this skill |

### Propose-first workflow (do not auto-edit)

1. Read `AGENTS.md`.
2. Identify the user's correction and translate it into a durable, repo-specific instruction.
3. Decide where it belongs:
   - Prefer editing the most relevant existing section.
   - If it introduces a genuinely new topic, propose a new `##` section near related content.
4. Draft the exact text change(s) as a small patch/snippet.
5. Ask for confirmation before applying:
   - "Apply these changes to `AGENTS.md`? (y/n)"

Only apply edits after the user confirms.

### Term branch (definitions go to `GLOSSARY.md`)

A definition is not a rule. "brain42 is the food log app" and "we call that a beat" settle what a word means. One clear statement is enough evidence: a definition does not need to recur before it is recorded.

1. Read `GLOSSARY.md` at the repo root, if it exists.
2. Draft one entry in this shape:

   ```markdown
   **Beat**:
   One timed unit of the video timeline, which the music cuts follow.
   _Avoid_: clip, segment
   ```

   - Write one or two sentences that say what the term is.
   - Add `_Avoid_` only when the user named synonyms to drop.
   - Bold any other glossary term that appears inside a definition.
   - Include only terms specific to this repo. General programming concepts do not belong.
   - If you inferred the meaning from code or docs and the user did not state it, add a line `_Status_: unverified` and say so when you propose the entry. Remove the line when the user confirms the meaning, not only the entry.
3. Show the exact entry and the target file, then ask: "Add this entry to `GLOSSARY.md`? (y/n)". Apply only after a yes.
4. Append the entry without reordering or rewording the ones already there. Acknowledge in one line.
5. If this is the first entry, start the file with a title and one sentence on what the project is:

   ```markdown
   # <project> glossary

   <One sentence on what this project is.>
   ```

   In the same message, propose one pointer for `AGENTS.md`, as a new `##` section near related content:

   ```markdown
   ## Glossary

   - Use the terms in `GLOSSARY.md` as defined there, and avoid the synonyms each entry lists.
   - When the code or the user's words conflict with a definition, flag the conflict instead of choosing a meaning.
   ```

6. Keep the glossary a glossary. If a definition needs implementation detail, a rule, or a decision, that part belongs in `AGENTS.md`, a spec, or an ADR, not here.

For "what does X mean here?": read `GLOSSARY.md` and answer from it. If the term is missing, say so and do not guess. Offer to add it once the user gives the meaning.

For "change X to Y" or "remove X": edit or delete that entry in place after the user confirms.

### Seamless integration rules

- Do not add dated changelog entries like "YYYY-MM-DD: correction".
- Update the existing prose/bullets/steps so the rule reads like it has always been part of the document.
- Keep formatting consistent with the surrounding `AGENTS.md` style.

### Contradiction checks

Before proposing a patch:

1. Scan `AGENTS.md` for conflicts with the new correction.
2. If a conflict exists, include conflict resolution in the proposed patch by rewriting/removing the conflicting lines.
3. If resolution is ambiguous, ask a single targeted question before proposing a patch.

For `GLOSSARY.md`: when a new definition contradicts an existing entry, show both and ask which one is current before editing.

Then scan repo-local guidance (if present):

- Compare `AGENTS.md` against `CLAUDE.md` and `.claude/CLAUDE.md`.
- Flag duplication and conflicts.
- Prefer consolidating into `AGENTS.md` as the canonical source of truth.

### Consolidation flow for CLAUDE.md files (if present)

If `CLAUDE.md` and/or `.claude/CLAUDE.md` exists in the repo:

1. Propose a consolidation patch to `AGENTS.md`.
2. After the user approves the `AGENTS.md` patch, propose what to do for each CLAUDE file:
   - Delete the file.
   - Replace the file with a symlink pointing to `AGENTS.md`.
   - Replace the file contents with a small stub that points humans/tools to `AGENTS.md` (fallback when symlinks are undesirable).
3. Confirm destructive actions (deletes) in a separate prompt.

Symlink directions (when chosen):

- `CLAUDE.md` -> `AGENTS.md`
- `.claude/CLAUDE.md` -> `../AGENTS.md`

### Notes for multi-instruction environments

Some harnesses merge multiple instruction sources and may apply conflicting rules non-deterministically. Prefer a single canonical source (`AGENTS.md`) and reduce parallel instruction files via consolidation + delete/symlink/stub.
