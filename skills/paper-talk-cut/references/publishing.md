# Final delivery after recording

## Full video and subtitles

Do this only when the user clearly says recording is finished or asks for the full video. TOOL and PROJECT below are the same as in the segment stage.

First check the footage locally, along with questions the user needs to decide. Even if you raised them while recording, handle every unanswered question here. Running these checks does not start a job on the GPU machine.

```sh
uv run "$TOOL" status "$PROJECT"
uv run "$TOOL" prejoin "$PROJECT"
```

1. Following [When speech or picture is in doubt](operations.md#when-speech-or-picture-is-in-doubt), recheck each segment's notes, warnings, kept content, and joins across segments, and verify the file count, order, and skip reasons. Look back especially at doubts in older projects that were written only in notes or chat, and add them to `prejoin.json`. If technical checks are unfinished, handle them first; they do not replace the content review.
2. While any question still needs a choice, send it to the user as the operations guide describes and stop before joining. Do not run `join`, join directly, or make final subtitles or the publishing draft first. After receiving and applying the decisions, run `prejoin` again. If there are no doubts, or all were handled according to the user's explicit decisions, the agent completes the local review directly, without asking the user to approve the whole video separately.
3. Use the `Editorial review ID` just reviewed as `CHECK_ID` below. The ID is bound to the originals, their order, the edit state, and the complete issue list. Any change requires rechecking the changed part and getting a new ID. Do not chain getting the ID and confirming the review into one command that nobody checks.

```sh
uv run "$TOOL" prejoin "$PROJECT" --check-id "$CHECK_ID"
uv run "$TOOL" join "$PROJECT"
```

- Before joining, check the actual files, order, and skip reasons, and handle every unchecked segment, suspected clipped word, and undecided retake as the operations guide describes. join joins the checked segments on the GPU machine, applies loudness correction only to the whole audio track, and measures again after the final AAC encode. The target is −14 LUFS with a tolerance of 0.2 LU, and the true peak must not exceed −1.5 dBTP. The frame count should equal the sum of the kept segments, and audio and video start and length errors should each be under 5 milliseconds.
- The command returns a local rough_cut/_data/assembly-… path. Only in this output folder, proofread final.srt, timing.json, report.json, and manifest.json, and prepare translations.json and publish.json. Subtitles are repositioned by the kept ranges, accumulating the offset from each segment's actual frame count, numbered continuously from 1 across the whole video, and the timeline is not reset. Do not join the original SRT files directly.
- Check the word order, English terms, and numbers against the original audio segment by segment, and keep what was actually said. Focus on the starts and ends across segments, retake joins, English words, and proper nouns, and fix speech recognition errors, broken words, and unnatural line breaks. Check the Simplified Chinese base against this video's glossary.json, and keep the official spelling of English terms. Before delivery, confirm the numbering is continuous, with no empty or overlapping subtitles and nothing past the end of the video, and that chapters and subtitles use exactly the same final clock.
- If a segment is redone or added, run join again, and rewrite the chapters from the new full-video subtitles. Never paste the previous version's chapters onto a new timeline.

## Timing calibration and translation

1. In the same GPU job, join decodes the loudness-processed final.mp4 and remeasures speech starts and ends with voice activity detection and 10-millisecond RMS. It moves a subtitle only when the boundary between speech and silence is clear and there is no competing boundary nearby, by at most 150 milliseconds on either side. It keeps the original cuts, word order, and uncertain times. timing.json records the millisecond values before and after each change and the items to check. Check each item in review, the joins across segments, and English words, and revise final.srt against the original audio if needed, keeping the total count and continuous numbering after calibration. When fixing line breaks, text and boundaries can be adjusted between neighboring entries. For older versions without a calibration record, reuse the existing rough cuts and run join again.
2. Finish proofreading the full Simplified Chinese subtitles first, making sure no sentence is missing. Then run the command below, which creates translations.json automatically. A local Simplified-to-Traditional conversion provides the Traditional Chinese draft. If the local dependencies are missing, run the command with `uv run` so they are installed from the script metadata.

```sh
uv run "$TOOL" localize "$PROJECT"
```

3. **The agent does the translation; the user does not fill in a form.** Read the context paragraph by paragraph, in batches of 30 to 60 lines, keeping the progress already reviewed. Proofread hant line by line, checking characters with multiple readings or meanings and technical terms. Translate zh faithfully into natural, concise English in en, and avoid stiff word-for-word translation. When a sentence spans lines, the word order can be rearranged, but facts, numbers, and qualifiers must not move out of their matching time span. Use the approved paper terms, and keep units, formulas, and names. Never copy the Simplified Chinese as the translation. Do not change id, clock, or zh. After checking every line, set the top-level reviewed to true.
4. Rerunning localize reuses the current unfinished translation draft. If the Simplified Chinese text or the timeline changed, rename the old translations.json to an unused backup name in the current assembly folder and rebuild, reusing only translated lines that were checked. deliver writes the three SRT files from the same Simplified Chinese clock, and rejects missing lines, wrong order, placeholders, empty translations, and an outdated base. Check the line count, display width, and readability of the three subtitle files before deciding chapter times.

The three subtitle tracks keep the bilingual result: Simplified Chinese for viewers in mainland China, Traditional Chinese for readers who use it (including family members who read Chinese), and English for everyone else.

## One publishing Markdown file

Read the whole video and write complete, ready-to-use copy. Write it in the language of the audience: English for Eric's YouTube channel or blog, and Chinese when the video is meant for Chinese-speaking viewers. Prefer the style and fixed links the author explicitly gave for this video. Do not add links, personal information, conclusions, data, or sponsorship that were not provided or verified. Write only the copy viewers will see, not the editing process, notes about AI, or work logs.

Write and review the title, thumbnail text, and description as described in [Publishing text](../SKILL.md#publishing-text). If the user provides the paper's address, keep a reliable link to the original.

- **Chapters.** Default to about 5 chapters, usually 4 to 6. If the user explicitly sets a number or asks for a detailed outline, follow that request. Read the whole video first, pick the few core questions viewers most want to jump to, and write one short, specific title for each chapter. The opening can be merged into the first topic. Group several figures, numbers, examples, and summaries under one argument into one chapter. Do not make a chapter per recording segment, and do not split by equal duration. If the default draft has more than 6 chapters, merge neighboring related topics first. A short video with few topics does not need to reach 5 chapters.
- **Placement and checks.** The first entry starts at 00:00. Each other chapter takes the first sentence in this version's final SRT that introduces the topic, rounded down to the second from its start time. Check that each chapter title summarizes the content up to the next chapter, that times strictly increase, and that each chapter, including the last, is at least 10 seconds. A video long enough should have at least 3 chapters. If a very short video cannot meet this, keep a truthful time index and tell the user the platform may limit how chapters are shown; do not invent topics. [YouTube chapters help](https://support.google.com/youtube/answer/9884579)

When only changing existing chapters, check the Markdown and SRT of the target version, and replace only the Chapters section of that draft. If there is a matching working draft, update its chapters too. Keep the video, subtitles, and other versions, and do not run join or deliver.

For full delivery, write publish.json in the current assembly folder. title, thumbnail (the thumbnail text), and description are complete text strings. Older drafts may have no thumbnail. chapters is an array in increasing time order, with each item written as `[start second, "chapter title"]`. The delivery command is:

```sh
uv run "$TOOL" deliver "$PROJECT" --base "$BASENAME"
```

BASENAME is, for example, 20261218 or 20261218_v2. The five files must share one unused name. Finally, put only the .mp4, .srt (Simplified Chinese), .zh-Hant.srt (Traditional Chinese), and .en.srt (English) with the same prefix, and one .md containing Title / Thumbnail / Description / Chapters, into final. Do not create separate title.txt, description.txt, or chapter files. Check that the five files are readable and written to disk, and that all jobs are cleaned up. Tell the user the local paths, and do not upload.
