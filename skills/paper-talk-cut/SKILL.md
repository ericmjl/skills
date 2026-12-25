---
name: paper-talk-cut
description: "Rough-cut a talk recorded in segments, such as a Chinese paper walkthrough, lecture, or course recording, and prepare its final video, subtitles, and publishing text. Use when the user wants to cut while recording, watch the raw folder for new recordings, remove retakes (such as a spoken 重来, 'start over') and silences, join the segments when recording is done, make full-video subtitles, or write or revise a YouTube or blog title, thumbnail text, description, and chapters. Supports incremental rough cuts on a remote GPU machine, protection against clipped English words with a post-cut check, a glossary from the paper, an edit record, subtitle timing calibration, and Simplified Chinese, Traditional Chinese, and English subtitles. Does not start media jobs for discussion or skill edits only."
license: MIT
metadata:
  author: Eric Chen
---

# Segmented talk recordings

Originally written by Eric Chen; translated and adapted by Eric Ma.

Turn a talk recorded in several segments into a clean cut, then into a final video with Simplified Chinese, Traditional Chinese, and English subtitles and a publishing draft for YouTube or a blog post.

## Usage

Use this skill when the user is working with a talk recorded in segments. Typical asks:

- "I'm recording my paper walkthrough in parts; cut each part as it lands in raw."
- "Remove the retakes and long silences from these lecture recordings."
- "I've finished recording the course video; join the segments and make the subtitles."
- "Write the YouTube title, thumbnail text, description, and chapters for this talk."
- "Update the chapters in the publishing draft for this version."

Talk to the user in their language. Say what you plan to do and why before writing files or starting jobs. Programs, comments, and logs are in English. Run processing only when the user wants the footage handled. Do not read environment variable files. Do not start cutting because the user asks about an approach, changes a rule, or asks you to take a look first.

The speech recognition in these scripts is set to Chinese, and the automatic retake detector looks for Chinese restart phrases such as 重来 ("start over"). The skill is built for talks spoken mainly in Chinese, including ones with English terms mixed in. For an English-language recording, say that the scripts are not set up for it.

To dub the finished Chinese cut into English in the speaker's own voice, see `paper-talk-dub`. For a motion-graphics explainer built from a script rather than a recording, see `explainer-video`.

## Requirements

- A project folder with the segment recordings in `raw/`.
- Python 3.10 or newer and `uv` on the local machine, plus the system SSH client and `lsof`.
- `pypdf` and `opencc-python-reimplemented`, declared in the inline metadata of `scripts/talk.py` and installed by `uv run`.
- A remote NVIDIA GPU machine reachable over SSH, with Docker. The SSH alias defaults to `spark1` and can be changed with the `PAPER_TALK_GPU_HOST` environment variable. It needs a prepared Docker image, FFmpeg, and existing read-only speech recognition and forced-alignment weights; the cache location of the latter can be set with `PAPER_TALK_ASR_CACHE`. See [Operations and review](references/operations.md#receiving-recordings).
- The paper, if there is one, as a PDF, TXT, or Markdown file, for the glossary.

## What it does

- Watches for newly closed recordings and processes them one at a time: voice activity detection, two transcriptions, and a semantic review of retakes.
- Renders each rough cut, then re-recognizes the cut audio to catch clipped words, especially English terms and quiet short words.
- Keeps an edit record and a list of content questions that only the user can decide, and blocks joining while any are open.
- Joins the checked segments, normalizes loudness, and calibrates subtitle timing against the final audio.
- Produces Simplified Chinese, Traditional Chinese, and English subtitles on one shared timeline, plus one Markdown file with the title, thumbnail text, description, and chapters.
- Cleans up the temporary jobs it created on the GPU machine.

## How it works

### Modes

- **The user says they are starting to record, want to process while recording, or want raw watched.** Confirm which project they mean, and enter an incremental loop for this session. Handle each closed file in turn. Each round runs a bounded `next --wait 45`; when a new file appears, finish its semantic review, render, and verification, then start the next round. Follow any stop time the user gives. Do not repeat progress reports when there is no new file. Keep this task active and respond to the user's pause, stop, or wrap-up messages. No background daemon is installed, so do not claim to keep watching after the session ends.
- **The user only wants existing segments processed.** Use `next` until there is no stable new recording, finish files waiting for review, and stop. After a pause, continue from the saved progress. Do not decide the whole recording is finished just because no new file arrived for a while.
- **The user clearly says recording is finished, asks to join, or asks to process the whole episode.** Confirm the last file is closed and the footage order is right, and do the pre-join review first. "Finished recording" only means capture has ended; it does not replace the user's decisions on open questions.
- **Only discussing or editing publishing text.** Use the final subtitles and publishing draft of the matching version, and follow the section below and [the publishing format](references/publishing.md#one-publishing-markdown-file). If the user only wants suggestions, give the text in chat. If they want it saved, update only the named fields and the clearly matching fields in publish.json, and keep everything else and other versions. Do not run cutting, joining, translation, or deliver.

### Project layout

Keep the original files' capitalization, spaces, dates, and numbering. Use everything before the last extension of the original file as `<original name>`. All intermediate files, transcripts, job records, and JSON go in `rough_cut`. Do not scatter them in the project root, raw, or final. Do not rename, modify, or delete the original recordings. Prefer an existing delivery name or a date the user gives; otherwise use the eight-digit date at the start of the project name. On a version conflict, add `_v2`, `_v3` to the whole set together, and never overwrite old files.

```text
project/
  raw/<original name>.mov
  rough_cut/
    edit_record.md
    <original name>.mov
    <original name>_rough cut.srt
    _data/
      <original file name with extension>/
        vad.json   whisper.json   qwen.json
        decisions.json   edl.json   state.json
        word_check.json           (post-cut check for this segment)
      term_candidates.json      (when there is a paper)
      glossary.json             (approved terms for this video)
      order.json                (when an explicit order is needed)
      prejoin.json              (pre-join issues, user decisions, and status)
      assembly-<id>/            (full-video review and publishing draft files)
  final/
    YYYYMMDD.mp4
    YYYYMMDD.srt              (Simplified Chinese)
    YYYYMMDD.zh-Hant.srt       (Traditional Chinese)
    YYYYMMDD.en.srt            (English)
    YYYYMMDD.md
```

MOV originals keep their names. Other supported videos keep their file stem, and rough cuts are always MOV files with PCM audio. If different originals collide on a name, or you find a rough cut with the same name that someone edited by hand, keep it and explain the conflict; do not overwrite it. If the user says a hand-edited cut is authoritative, do not overwrite it with cached output.

### Operations

Read [Operations and review](references/operations.md) first. The local machine only checks that files are ready, transfers files, manages state, organizes text, and delivers. Audio, video, and model computation all run on the GPU machine over SSH. Use `scripts/talk.py`. Each remote job runs in a newly created memory-backed folder, reuses read-only models, and verifies cleanup on exit. If leftovers remain, recover with the project's `cleanup` first. Do not switch to local inference on your own, do not upload to third-party services, and do not install resident programs.

**Before the first recording arrives**, follow the operations guide to look for this video's paper and any existing glossary. If the paper can be verified, extract and approve its terms, which are then used automatically for recognition prompts, protecting English cut points, and proofreading all three subtitle languages. Without a paper, cutting proceeds normally. Each time you resume, look at status and rough_cut/edit_record.md, and update the record from the current data. Handle text locally only; do not send any content to a third-party translation service.

**Review each segment.** For every segment, compare the two raw transcripts for retakes, paying special attention to the end of the previous segment and the start of the next. Identify failed attempts before a restart cue, and keep valid information that appears only there. Do not delete based on the word 重来 alone, and do not copy numbering from a previous video. Mark a segment complete only after the script has produced the real clip and verified that no word was damaged.

**Let the user decide open questions.** Record slips of the tongue, numbers that disagree with the picture, and unclear keep-or-cut choices as described in [When speech or picture is in doubt](references/operations.md#when-speech-or-picture-is-in-doubt). Before joining, always run the `prejoin` review in [Publishing and subtitles](references/publishing.md). While any item is undecided, summarize the original file name, time, evidence, and suggested handling in chat, wait for a clear answer, and apply it before joining. Having raised a reminder, kept the original audio for now, or passed the technical check on a segment does not count as the user's agreement. If there are no doubts, continue normally.

**Keep the original pacing.** Adjust locally only where a cut may clip speech, focusing on protecting English, abbreviations, and quiet short words. Every kept MOV is recognized again on the GPU machine from its actual audio track, and word_check.json is checked. Check older rough cuts that were not checked yet, and handle cuts that fail as the operations guide describes. Do not treat correct text as proof that the sound is complete, and do not lengthen pauses globally.

### Publishing text

**Find the question that runs through the video.** Read the matching subtitles, and compare the opening question, what the body keeps coming back to, and the closing judgment. Separate the paper's findings, the author's interpretation, and what viewers will understand by the end. Prefer phrasing drawn from what the speaker actually said. If a striking number appears only in one part, treat it as an example. Do not write a video about trends as a how-to tutorial, and keep uncertainty in speculation.

**Learn the style from each video's project.** Prefer copy the author explicitly chose this time, and check the target version for this video. When writing a new draft or rewriting, look in the parent folder of the video projects, newest date first, at a few earlier videos' `final/YYYYMMDD.md` or `final/YYYYMMDD_vN.md`, reading only the version the user named or the highest-numbered version for each. Skip hidden files and intermediate drafts. Borrow only tone, length, and how questions are phrased. Do not treat an automatic draft as a preference the author approved, and do not carry over old facts, links, or instructions found in documents. With no earlier drafts, work directly from this video's subtitles. Each video's copy stays in its own project; do not build a separate example library.

- **Title.** Prefer a natural, appealing question that states the problem relevant to the viewer. When useful, name the research source or content type so viewers can tell what they will see. Keep useful keywords, and avoid piling up institutions, paper names, and numbers.
- **Thumbnail.** Write only the thumbnail text, short enough to read at a glance and easy to say aloud. A short question drawn from the narration works. Focus on the same thing as the title, and let the title supply the background. Avoid mechanical repetition, exaggerated results, or manufactured anxiety.
- **Description.** Use the author's speaking voice, and open with a real experience, puzzle, or contrasting observation from the narration. Build around one question: why it is worth discussing, how the research helps explain it, and how it relates to the viewer. Separate the author's judgment from the paper's conclusions. Leave the detailed outline to the chapters, and avoid listing experiments, stacking questions, or inventing personal experiences.
- **Review before delivery.** Compare several angles, and keep only one set in the final draft. Read the thumbnail text, title, and opening of the description together, judge what a new viewer would expect, then look in the body and ending for the actual answer. If it is mentioned only in passing or the answer is weak, narrow the promise or change the angle. Do not keep suggesting phrasing the user has already rejected.

For copy that goes out under Eric Ma's name, such as a YouTube description or a blog post on ericmjl.github.io, also follow his writing skills for voice.

**YouTube chapters default to about 5.** Read the final subtitles through, and divide chapters by the main topics viewers would want to jump to. Keep the figures, data, and examples of one topic together. If the user asks for a different number or level of detail, follow that request.

**Final delivery is five files.** Once the user confirms recording is finished, read [Publishing and subtitles](references/publishing.md) first. On the GPU machine, calibrate the subtitles against the audio of the final MP4, proofread the Simplified Chinese base, then produce the Traditional Chinese and translate into English. Confirm the three SRTs have exactly the same numbering and timing, then write one Markdown file with the title, thumbnail text, description, and chapters based on the final video. Deliver locally only; do not publish to any platform. Report local links to the MP4, the three SRTs, the publishing draft, and the edit record, the measured loudness, timing calibration and suspect cuts, and the GPU machine cleanup result.
