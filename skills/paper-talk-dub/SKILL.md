---
name: paper-talk-dub
description: "Dub a finished talk video into English in the speaker's own cloned voice, and line the English narration up with what happens on screen: handwriting, circled annotations, pointing at figures, and page turns. Use when asked to make an English version of a recorded paper talk, conference talk, lecture, or course video that was spoken in Chinese or in mixed Chinese and English; to preview a short English dub before doing the whole video; to resume or revise an English dub; or to compare two dub versions of the same video. Keeps bilingual Chinese and English material, including mixed-language speech where the speaker says a sentence in English and repeats it in Chinese. Not for subtitle-only translation, rough cutting, or planning discussions."
license: MIT
metadata:
  author: Eric Chen
---

# Paper talk dub

Originally written by Eric Chen; translated and adapted by Eric Ma.

Turn a finished talk recording into an English version narrated in the speaker's own voice. The English audio is timed so that spoken phrases land with the matching on-screen action, such as a word being written, a number being circled, a pointer on a figure, or a page turn.

## Usage

Use this skill when the user wants an English dub of a recorded talk. Typical asks:

- "Make an English version of this recorded paper talk."
- "Dub this conference talk into English in my voice."
- "Preview the first 20 seconds of the English dub of this course video."
- "Revise the English dub so the narration matches the annotations."
- "Compare the old and new English dubs of this video."
- "Resume the English dub that stopped partway."

First work out whether the user wants a preview, a full video, a continuation of an existing version, or only a discussion or maintenance of the skill. Run production steps only when the user clearly asks for production. If they only want to discuss, install, edit, or inspect the skill, do not create project folders, process media, or connect to the GPU machine. Tell the user the scope of this run and where files will be written, and follow the project's own conventions.

This skill takes a talk that is already cut. To rough-cut segmented recordings of a Chinese talk first, see `paper-talk-cut`. For a motion-graphics explainer built from a script rather than a recording, see `explainer-video`.

**Language direction.** The scripts dub into English: the voice model speaks English, and the check that listens back to each take recognizes English. The source talk is normally Chinese, or mixed Chinese and English. Dubbing the other way, from English into Chinese (for example, a Chinese version of an English course video for family members who speak only Chinese), is not supported by these scripts. Say so rather than forcing the pipeline.

## Requirements

- A finished talk video in the project, with its Simplified Chinese `.srt`. An English `.srt` and a Markdown notes file are optional.
- A short reference clip of the speaker's own voice, described in [references/voice-a.json](references/voice-a.json). Use it only for dubbing the speaker has authorized.
- Python 3.10 or newer and `uv` on the local machine, plus the system SSH client.
- A remote NVIDIA GPU machine reachable over SSH, with Docker. The SSH alias defaults to `spark1` and can be changed with the `PAPER_TALK_GPU_HOST` environment variable. On that machine the pipeline expects two local Docker images, an existing read-only speech recognition checkpoint, and FFmpeg. Exact names are in `scripts/worker.py`.
- A local folder for the saved voice profile, set with `PAPER_TALK_VOICE_LIBRARY`. It defaults to `~/.local/share/paper-talk-dub`.
- Network access on the GPU machine the first time, to fetch the public voice model weights. Media, voice samples, and text are never sent to a third-party service.

## What it does

- Picks the finished source video and its subtitles, and records a run under `english/_data/<run>/`.
- Rewrites mixed Chinese and English speech into English that says each idea once.
- Scans the picture for page changes, new pen strokes, and pointer movement, and plans anchors that tie English phrases to those actions.
- Clones the speaker's voice from one saved reference and generates the English narration in batches, then listens back to each take and flags differences.
- Builds timed English subtitles, and for a full video an English title, description, and chapters.
- Renders a review copy, checks it frame by frame and by listening, normalizes loudness, and delivers the MP4, SRT, and Markdown locally.
- Cleans up the temporary files it created on the GPU machine, and can resume an interrupted run.

## How it works

### Scope

- Work from the project root. Prefer the finished Chinese video the user names. Otherwise look in `final/` for the Chinese MP4 of the matching version, its Simplified Chinese `.srt`, and the optional `.en.srt` and `.md`. Confirm the timeline belongs to the same cut. If several versions could match, ask first. No separate Chinese script or English recording is needed.
- Project output goes only in `english/`. Each version's working files and job records go in `english/_data/<run>/`. Preview MP4, WAV, and SRT files go in `english/preview/`. Full-video MP4, English SRT, and the English MD with title, description, and chapters go in `english/final/`. Never overwrite an existing preview or delivery. Do not write to `raw/`, `rough_cut/`, or `final/`, and do not start, stop, or change other sessions, the Chinese cutting pipeline, or watcher jobs.
- Reuse one saved voice across projects: the speaker's chosen reference voice, called profile A here. New plans keep `ref.profile = experiment-a`. On the first real dub, extract the full voice features from the reference clip and its verbatim transcript in [references/voice-a.json](references/voice-a.json), and save them under `_voice/experiment-a/` in the voice library. After that, load the saved features directly. Do not pick a new sample for each video, and do not re-clone from an English preview. If the profile is missing or fails verification, check the source first. Never switch speakers, switch to another profile, or fall back to a speaker-embedding-only mode.
- The local machine handles text, scheduling, file checks, and archiving. Audio and video processing, voice cloning, English listen-back recognition, assembly, and loudness measurement run on the GPU machine. Do not publish or upload the result.

### Steps

Details are in [Dubbing and delivery](references/workflow.md). Use this skill's own `scripts/dub.py`, which is independent of the cutting skill. Do not copy the scripts into the project.

1. After a clear production request, choose the source and scope. When continuing, check `source.json` and `plan.json` and keep the original run. A preview must use `--preview START END`; do not widen it to the full video on your own.
2. Read neighboring subtitles together and apply the [mixed-language rewrite rules](references/workflow.md#mixed-chinese-and-english-speech). If an English sentence is followed by its Chinese translation, say the idea once in English. Keep any explanation, example, or judgment the speaker adds. Existing English subtitles are only a reference. The spoken script and the displayed English subtitles come from the same rewritten text. If there are no usable subtitles, get a reliable transcript of the same version first. Never substitute a similar version or invented text.
3. New runs keep `screen_sync` and `action_review`. For a revision, use `reuse` to import the scan of the same source and the fixed checklist from the previous version. If there is no scan, run `scan` as described in [Screen sync and review](references/screen-sync.md). Narration is generated per natural paragraph, and the picture is timed within each paragraph by its actions. First record which objects are pointed at, written, numbered, or turned to, and in what order. Fill in `actions` for segments that are easy to confuse, use `anchors` for specific actions, use `proof` for moments that need checking, and keep the silent writing time that is needed. Read the English script through to confirm nothing is translated twice and no interpretation is missing, then run `check`.
4. Check the English number readings printed by `check`; subtitles keep the original written form. `speak` generates the dub in parallel batches, packs each batch for return, verifies it, and retries failed segments individually. Use `review.json` to check the content differences flagged by listen-back recognition, displayed numbers, and captions that flash by. Each subtitle has at most two lines of at most 42 characters.
5. Follow the [two review rounds](references/screen-sync.md#two-review-rounds): check every flag, keep the reference windows fixed from the previous version, and recheck every rewrite, missing item, and speed anomaly. The agent does the checking, correcting, and recording; routine review is not handed to the user. Update subtitles and chapters to the English clock. The first `render` only makes a review copy. It keeps every English utterance and does not rebuild lip movement. If interrupted, resume as described in [Recovery and cleanup](references/workflow.md#recovery-and-cleanup).
6. Finish the second review round against the decode check, the frames before and after each action in the review copy, and the pronunciation records. **For every full video, including revisions and resumed runs, the agent carries out the [final check before delivery](references/workflow.md#final-check-before-delivery) on its own, without waiting for the user to ask or to review.** The first `render` fully decodes the review MP4, checks timestamps, black frames, and silence, and takes samples. Listen to each sampled clip, watch the matching continuous frames, check subtitles and chapters, and record the evidence. Resolve every doubt first. If you find a problem, fix it and review again. Previews keep the original two review rounds.
7. When everything passes, run `render` again with the same token, and check `delivered.json` and the delivered files. After AAC encoding, the measured loudness must be −14 ±0.2 LUFS and the true peak no higher than −1.5 dBTP. Report local links, measured results, what was listened to, conclusions on anomalies, and the cleanup result. Keep full-video machine checks, listened samples, text windows, and screen actions distinct.
8. When the user wants to see how a revision of the same video turned out, pick representative actions as described in [Comparing revisions](references/screen-sync.md#comparing-revisions), build a local page that switches between the two versions with `scripts/compare.py`, and check the phrase windows that can be compared.

### GPU machine cleanup

Each `speak` and `render` uses only this run's `/dev/shm/dub-<random id>` on the GPU machine and temporary containers named with that id. The scripts record the job locally before touching the remote machine, and try to clean up and recheck both on normal completion and on failure. Never run a machine-wide cleanup, stop resident services, or delete existing models, images, or other jobs. If the connection drops, the process is killed, or cleanup fails, follow [Recovery and cleanup](references/workflow.md#recovery-and-cleanup). If there is no verified cleanup receipt, say clearly that cleanup has not been verified.
