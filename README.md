# Skills

This repository contains custom skills following the [Anthropic Agent Skills Specification](https://github.com/anthropics/skills).

**[Browse all skills →](https://ericmjl.github.io/skills/)** — a searchable catalog of every skill in this repo, plus prompt cards that teach how to use them.

**[What are agent skills?](docs/agent-skills-overview.html)** — Single-file HTML overview (open in a browser): definition, how they work, FAQ, and spotlights on selected skills.

## What are skills?

Skills are folders of instructions, scripts, and resources that AI agents load dynamically to improve performance on specialized tasks. Each skill teaches an agent how to complete specific tasks in a repeatable way.

## Structure

Each skill lives in its own directory under `skills/` with:

- `SKILL.md` - Required. Contains YAML frontmatter (name, description) and markdown instructions.
- Supporting files - Scripts, references, or other resources the skill needs.

## Available skills

### awesome-marimo-notebook

Location: `skills/awesome-marimo-notebook/`

Build an awesome marimo notebook that brings a research paper or dataset to life — for competitions, tutorials, demos, or blog companions. Covers narrative arc, custom anywidget patterns, wigglystuff CellTour, GPU as measurement instrument, memory-efficient training, parallel review subagents, and walkthrough video scripts.

### gh-daily-timeline

Location: `skills/gh-daily-timeline/`

Reports your GitHub activity for a specific day using the `gh` CLI. Shows commits, issues, and a chronological activity timeline. Use when you need a detailed, event-by-event recap for one date.

### gh-activity-summary

Location: `skills/gh-activity-summary/`

Generates a markdown-friendly summary of your GitHub work over a date range (default: last 7 days). Lists commits, PRs created/merged, reviews, and issues with summary counts. Use for status updates, retrospectives, or piping into an LLM.

### gh-cli

Location: `skills/gh-cli/`

Comprehensive GitHub CLI operations skill for common tasks like creating PRs, viewing GitHub Actions logs, managing issues, reviewing code, and more. Use this when you need to interact with GitHub repositories directly from the command line without switching to the browser.

### pr-review

Location: `skills/pr-review/`

PR code review with gh: pull the diff and checks, flag sensitive paths, two-pass findings graded critical/optional/trivial, then draft comments and post via gh api only after an explicit yes. Use when reviewing a GitHub pull request or re-reviewing after new commits.

### marketing-copy

Location: `skills/marketing-copy/`

Write, review, and critique marketing copy using proven copywriting frameworks (F.R.E.D. avatar, headline formulas, PAS / benefit / before-after-bridge, email sequences, offers and risk reversal, stealth closes). Use when generating or auditing sales copy, headlines, bullets, emails, landing pages, or ad copy.

### ml-experimentation

Location: `skills/ml-experimentation/`

Conduct machine learning experiments from planning through evaluation and report writing. Covers single-hypothesis scoping, fast iteration loops (&lt; 60 s), targeted logging (loguru, .log files), JOURNAL.md protocol, quick vs full run artifact split, data-backed diagnostic plots (WebP), and scientific report writing. Use when running ML experiments, testing hypotheses, training models, or writing up results.

### skill-creator

Location: `skills/skill-creator/`

Guide for creating effective skills. Use when you want to create a new skill (or update an existing skill) that extends an agent with specialized workflows, tool integrations, or repo conventions. Includes init, edit, and package workflow.

### youtube

Location: `skills/youtube/`

Comprehensive YouTube operations using yt-dlp. Download videos and audio, extract transcripts and subtitles, get video metadata, work with playlists, download thumbnails, and inspect available formats. Use this for any YouTube content processing task including transcript extraction for research or creating audio archives.

### agents-md-improver

Location: `skills/agents-md-improver/`

Keeps repo-local agent instructions consistent by proposing updates to `AGENTS.md` when a user corrects the coding agent or asks to change `AGENTS.md`, `CLAUDE.md`, `.claude/CLAUDE.md`, or `GEMINI.md`. A definition ("X means Y") goes to a `GLOSSARY.md` at the repo root instead: created on the first term, proposed before it is written, and marked unverified when the agent inferred the meaning. Also proposes consolidation and follow-up delete/symlink/stub actions for repo-local `CLAUDE.md` files.

### publish-to-google-docs

Location: `skills/publish-to-google-docs/`

Quickly publish markdown notes to styled Google Docs using pandoc and a Word template. Converts markdown to docx with template styling, then uploads to Google Drive. Use when you want to publish markdown content to Google Docs with consistent branding.

### writing

Location: `skills/writing/`

A short router for any writing or drafting task. Load it first; it names the order of passes (coherence, then dedup when it applies, then voice if a voice skill is available, then the tough-writing-professor editorial review, then processing-friendly-prose last) and which specialized skill to use for blogs, notebooks, video scripts, handoffs, email, and academic papers.

### video-script-writing

Location: `skills/video-script-writing/`

Retention-first video script writing for any purpose (founder story, landing-page conversion, YouTube explainer, short-form, demo/testimonial). Grounded in viewer-attention research: hook concreteness tests, open-loop architecture, spoken-register drafting, speech-rate bands, cut rhythm and caption specs, and per-purpose benchmarks. Use when writing, revising, or auditing a video script, or when asked whether a script will hold attention.

### coherent-writing

Location: `skills/coherent-writing/`

Improve coherence in drafts through a five-pass workflow: resolve conflicts in the argument, fix logic inside paragraphs, smooth section and paragraph transitions, and run a final coherence audit. Use when a draft feels choppy, jumps, or contradicts itself, and you want the ideas to connect without adding new points.

### blog-explainer-prose-dedup

Location: `skills/blog-explainer-prose-dedup/`

Tighten long explainer or tutorial posts by giving each fact one home and replacing repeat explanations with short pointers. Also checks that the takeaway covers what the post actually went deep on. Distinct from coherent-writing (flow) and processing-friendly-prose (sentence shape).

### tough-writing-professor

Location: skills/tough-writing-professor/

A demanding editorial review by a fresh agent, with sentence-by-sentence margin notes that cut filler and check the draft against the standards of its genre. Always run it on drafts made from transcripts or dictation.

### processing-friendly-prose

Location: `skills/processing-friendly-prose/`

Revise prose so it is easier for a human reader to process. Unpacks stacked nouns, keeps optional "that", keeps subjects close to their verbs, and avoids other dense sentence shapes that make reading harder even when the grammar is fine. Grounded in Clark, Martin, and Mahowald (2026). Use as a final pass after coherent-writing or blog-explainer-prose-dedup, or when a draft feels hard to read or overly compressed.

### explainer-video

Location: `skills/explainer-video/`

Make a narrated problem-chain explainer MP4: the viewer is the builder, the naive version fails, and each real feature arrives as the fix. Two formats: `short` (60-90 s vertical) and `build-up` (a few minutes). Narration comes from a cloned voice in `voices.yaml`, with a pronunciation lexicon in front of TTS, music-synced cuts, and a HyperFrames render. The clone clip lives at `~/.voice/reference.m4a` (not in git). Primary voice is Fun-CosyVoice3 on CUDA. Mac fallback is Chatterbox Turbo. Use `video-script-writing` for the spoken script alone, and `motion-graphics-video` for a music-led piece with no cloned narration.

### motion-graphics-video

Location: `skills/motion-graphics-video/`

Create finished motion graphics videos (MP4) end to end with a free, local, deterministic pipeline: story brief with a crew persona, reference-derived style guide plus a banned-defaults list, audio-first production (ACE-Step 1.5 local music generation, code-synthesized sound effects, optional Kokoro voiceover, bundled scripts for SFX/beat-grid/contact-sheet/verification), shot list cut to a measured beat grid, Hyperframes HTML+GSAP compositions rendered by headless Chrome and FFmpeg, and contact-sheet self-critique loops until every shot grades 8+. Use when asked for a motion graphics video, kinetic typography piece, lyric video, product teaser, launch film, or showreel-style MP4. For Remotion/React codebases use `remotion-video` instead.

### evident-charts

Location: `skills/evident-charts/`

Makes explanatory charts whose point is evident, using evidence-tagged dataviz rules with deterministic check scripts. Use whenever you create, revise, restyle, or review a chart, plot, graph, or figure: matplotlib, seaborn, pandas .plot, ggplot2, Plotly, Altair/Vega-Lite, D3, or any PNG/SVG chart. Each rule is tagged `[E]` (experimental evidence), `[P]` (practitioner consensus), or `[T]` (taste) and cited in `references/sources.md`.

Vendored from [rhiever/evident-charts](https://github.com/rhiever/evident-charts) (MIT, © Randal S. Olson). Treat this directory as upstream-owned: report fixes upstream and re-vendor rather than editing in place, so future updates apply cleanly.

### data-visualization-master

Location: `skills/data-visualization-master/`

Master skill for creating, critiquing, and improving data visualizations. Synthesizes the complete Nature Methods "Points of View" column series (43 columns by Bang Wong, Martin Krzywinski & coauthors, with Crossref-verified DOIs) with the evidence-tagged rules of evident-charts and the experimental graphical-perception literature. Every rule carries a citation key resolving in `references/sources.md`.

Self-improving: a scheduled GitHub Actions workflow runs the `pi` coding agent, which searches the visualization literature, verifies sources, and opens pull requests proposing cited rule updates (`references/research-protocol.md` is the agent's operating manual; `references/research-log.md` holds the run history).

### prompt-card

Location: `skills/prompt-card/`

Builds a brief, interactive prompt card that teaches readers one fill-in prompt. Each numbered, color-coded slot shows a "why it matters" note on hover, and an "Interacts with" section names the skill or `AGENTS.md` instructions the prompt relies on. It ships as a standalone HTML page or as an inline Obsidian snippet with companion CSS. Use when you want to show readers the prompt you use for a skill or workflow, for example at the end of a blog post section.

### obsidian-landing-page

Location: `skills/obsidian-landing-page/`

Builds a polished DataviewJS landing page for an Obsidian knowledge vault laid out as an index note plus flat `raw/`, `MOCs/`, and `evergreen/` folders. It walks the agent through eight steps, from a read-only survey of the vault to checking that the page renders, and ships a starter CSS snippet, a starter dataviewjs note, and a read-only stats script. Every count comes from links and file times, not custom frontmatter. Use when you want a home page or dashboard for your vault.

## Self-improving skill automation

`.github/workflows/dataviz-research.yml` runs monthly on the first Sunday (14:00 UTC — cron can't express "first Sunday", so the job gates on day-of-month ≤ 7 and skips other Sundays) and on demand (with an optional focus topic; dispatch bypasses the gate). Each run:

1. Installs the [pi coding agent](https://github.com/earendil-works/pi) headlessly (`pi --print`) with an Exa MCP server configured for literature search.
2. Executes the research protocol in `skills/data-visualization-master/references/research-protocol.md`: search → fetch and verify sources (DOI checked against Crossref) → propose cited rule updates.
3. Pushes a `research/dataviz-<date>` branch and opens a pull request with a findings report. No-change runs produce a report and no PR.
4. Enforces guardrails: the diff may touch only `skills/data-visualization-master/`; the agent never merges — every PR is reviewed and merged by a human.

Setup: add repository secret `ZAI_API_KEY` (required — the Z.ai key is minted in the Z.ai console and stored in 1Password) and `EXA_API_KEY` (optional, avoids free-tier rate limits), plus optional `PI_MODEL`/`PI_PROVIDER` variables (defaults `glm-5.3-flash` / `zai`, verified entitled on the CI key). Trigger manually from the Actions tab to test.

## Adding new skills

Create a new directory under `skills/` with a `SKILL.md` file:

```markdown
---
name: my-skill-name
description: A clear description of what this skill does and when to use it (min 20 chars)
license: MIT
---

# My Skill Name

Instructions for the agent to follow when this skill is active.
```

The `name` field must match the directory name (lowercase with hyphens).

## Installing these skills

To install skills from this repository, you need either `uv` or `npm`:

| Method | Command |
|--------|---------|
| uv | `uvx deno -A npm:skills add ericmjl/skills` |
| npm | `npx skills add ericmjl/skills` |

## Using these skills

These skills are compatible with:

- **Cursor**, **OpenCode**, **GitHub Copilot**, **Codex** — via the standard `.agents/skills` (repo) and `~/.agents/skills` (global) paths
- **Claude Code** — via native skills support (`.claude/skills/`; not yet using `.agents/skills`)
- **Standalone use** — by running the scripts directly
