---
name: video-editing
description: >-
  Edit one long take with spoken editing instructions or segmented talks, lectures, course videos and paper walkthroughs in English,
  Chinese or both. Sync separate voice, camera and screen recordings, choose layouts, transcribe raw footage, identify retakes and pauses, render
  a rough cut, prepare three subtitle tracks and make an offline HTML page for
  looping, comparing and approving edits. Optionally dub a finished talk into English.
license: MIT
metadata:
  author: Eric Chen
---

# Video editing

Originally written by Eric Chen; translated and adapted by Eric Ma.

## Usage

Start with one continuous recording, including any conversation with a live
voice-editing tool. You can also work through multiple recordings in order.
For a separate microphone and simultaneous cameras or screen captures, follow
[Edit simultaneous recordings](references/multitrack.md). Use the voice filename
for the whole take and check sync before approving cuts.

Use this skill when someone gives you footage to edit or wants to review a cut.
Start with the review page if they already have a video and a list of edits.
For motion graphics built from a script, see [explainer-video](../explainer-video/SKILL.md).

Keep the original recordings intact. Work only on the requested project.
If the user wants to discuss an edit, leave the media alone.

## Requirements

- Use a Mac or Linux machine with Python 3.11+, uv, lsof, FFmpeg 7+ with
  libx264, and ffprobe. Allow room for intermediate video and uncompressed audio.
- For transcription, configure a speech executable as described in
  [Backends](references/backends.md). The text provider, second recognizer,
  remote GPU and voice synthesis are optional.
- Put closed recordings in the project's `raw/` directory. Keep their filenames.
  Set `PROJECT` to the project directory and `TOOL` to the absolute path of
  this skill's `scripts/talk.py`.

## What it does

The reviewer opens one local HTML file beside the MP4. Each marker shows why
the edit was made and the words around it. The reviewer can switch between the
original and the cut, loop a join, write notes and export decisions.

The same delivery includes Simplified Chinese, Traditional Chinese and English
subtitles on one clock. The working directory holds the transcripts, edit
decision list (EDL), word checks and a readable edit record. Keep these for revisions.

## How it works

### 1. Inspect the project and transcribe one recording

```bash
uv run "$TOOL" status "$PROJECT"
uv run "$TOOL" next "$PROJECT" --language auto
```

Before `next`, if the user supplied a paper, run
`uv run "$TOOL" terms "$PROJECT" --paper paper.pdf` and check the
[glossary and editing files](references/editing.md). Use `en` or `zh`
when the recognizer needs a language. Keep mixed-language words in the transcript.

For a recording session, repeat `next --wait 45` with the project argument
while the user wants you to watch. Complete each file as it arrives. An empty
queue tells you nothing about whether recording has ended.

### 2. Review the proposed cuts and render each file

Read [Spoken directions](references/directives.md) before analysis if a live
log is available. Review every span in `directives.json` against the audio.
Always remove director notes and voice commands. Keep their instructions in
the edit record and check each target before approving the seeded cuts.

Read the transcripts alongside `proposal.json` and inspect neighboring takes.
The proposal lists pauses through the retained frame ranges and flags repeated
openings and cues such as 重来 or “start over”. If a text provider is configured,
you may also see suggested removals. In either case, **you decide the boundaries**
and write `decisions.json` using the [editing guide](references/editing.md).
Check the picture before shortening pauses during writing or demonstrations.

```bash
uv run "$TOOL" render "$PROJECT" --file "$RAW_FILENAME"
uv run "$TOOL" status "$PROJECT"
```

Review the actual sound at flagged edges. Resolve word checks and log questions
as you go. Repeat for every file. To resume, read `rough_cut/edit_record.md`
and the pending issues before continuing.

### 3. Resolve questions before joining

When the user asks for the full video or confirms capture is complete, verify
the order, skipped takes, facts, screen actions and joins. Run
`uv run "$TOOL" prejoin "$PROJECT"`. Ask all unresolved questions together,
giving the file, time, evidence, impact and recommendation for each. Apply only
explicit answers. Recheck affected files and run prejoin again.

Read the report before using its review ID. If there are no open questions,
complete the review yourself.

```bash
uv run "$TOOL" prejoin "$PROJECT" --check-id "$CHECK_ID"
uv run "$TOOL" join "$PROJECT"
```

### 4. Proofread, translate and prepare the review page

In the assembly directory printed by `join`, inspect `timing.json` and proofread
`final.srt` against the recording. Run `uv run "$TOOL" localize "$PROJECT"`.
Finish all three tracks in `translations.json`, check every cue and mark the
translations reviewed. See [Editing files](references/editing.md) for the
format and optional publishing draft.

```bash
uv run "$TOOL" deliver "$PROJECT" --base 20261225
```

Use the project's date and an unused suffix such as `_v2` for each revision.
Open the resulting HTML in `final/`, test both sides of a splice and check
the subtitles. Follow [Review and revisions](references/review.md) to apply
feedback. For an authorized English voice track, follow [Dubbing](references/dubbing.md).

When the reviewer returns an export, run
`uv run "$TOOL" apply-review "$PROJECT" --decisions exported.json`.
Read the resulting `review_decisions.json` before changing any edits.
The command records feedback only. Follow the revision guide above to
apply rejected edits and verify the new cut.

Give the user the HTML link first, then the MP4, subtitles, edit record and
any requested draft. Report loudness, remaining limitations, which passages
you heard and what you checked automatically. Keep everything local unless
the user explicitly asks to publish.
