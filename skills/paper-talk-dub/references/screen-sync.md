# Screen sync and review

New runs keep `screen_sync: true` and `action_review: true`. Work inside the same project. `DUB` is this skill's `scripts/dub.py`, and `RUN` is the new run name. Run these steps only when production was clearly requested. Follow the main workflow's rules for the trusted GPU machine, isolation, verification, and cleanup.

## Find the on-screen actions first

```bash
uv run "$DUB" scan RUN
```

The scan covers the selected range. On the GPU machine, FFmpeg and Pillow take 5 samples per second and produce `screen.json`, `events.json`, and `overview.jpg`. Use the scan that matches this source video; do not borrow one from another version. An event's `at` and `end` are seconds in the source video, and `box` is based on 640×360. Large page changes, colored pen strokes that appear continuously and stay briefly, and local movement are recorded as `page`, `ink`, and `pointer`. These are only clues. A camera feed, animations, and toolbars can cause false positives, while gray or black pen strokes, a pointer that sweeps past quickly, and still gestures can be missed. Do not treat the number of events as the number of strokes.

Read the source subtitles through, together with the overview and any existing edit records. Focus on places where several objects are drawn in sequence, numbers are circled, axes are pointed at, writing continues after the narration stops, charts switch, and pauses span sentences. If the original recording has kept ranges, map them back to the finished Chinese video using the matching edit frame table, join order, and later recuts. Verify the source version. Do not treat a pronunciation protection zone as writing time. If needed, recheck key frames with `screen.py source-stills` in an isolated job on the GPU machine: give it a `points.json` array of absolute seconds, upload the `source.mp4` of the same version and the script, and retrieve `stills.jpg`. Never send frames to an external recognition service.

## Translate and fill in the plan

Keep the order of important actions. For example, if the speaker explains the input before the payoff, the English explains them in that order too. Do not reorder the picture to suit English word order. One action corresponds to a group of English words; do not track every stroke. Natural speech can be merged, and sentences are split again only when meaning or the page conflicts.

```json
{
  "start": 40.0,
  "spoken": "Imagine one manager here, with a team of agents below.",
  "display": "Imagine one manager here, with a team of agents below.",
  "actions": {
    "object": "Manager first, reporting team second",
    "sequence": ["one manager", "team of agents"],
    "bindings": ["one manager", "team of agents"],
    "exclude": ["two managers"]
  },
  "anchors": [
    {"at": 40.8, "phrase": "one manager", "edge": "mid", "kind": "ink"},
    {"at": 42.3, "phrase": "team of agents", "edge": "start", "kind": "ink", "protect": true}
  ],
  "max_speed": 1.25
}
```

- Before rewriting, determine from the source which object appears first, the counts and units, and which sentence is still about the previous page. Fill in `actions` for two or more objects that are easy to confuse, neighboring values, left and right figures, or explanations that cross pages. Record in English the `object`, the phrases that must appear in order in `sequence`, the phrases that should be bound to actions in `bindings`, and the phrases that must not appear early in this unit in `exclude`. Check the displayed text, the spoken text, and the recognition result separately. For repeated words, use unique context, and if needed give objects in `sequence` a `phrase` and an `occurrence`. Avoid reusing the same keyword across different semantic roles. At a page turn, if the end of the old page lags, move that ending into the previous unit first, then let the new page start with its matching topic.
- `proof` is an optional list of source samples, for example `[{"at":40.25,"label":"Entry to hierarchy diagram"}]`. Unit boundaries, pointer-only actions, and actions that automatic detection missed can also be listed. Record existing doubts with `revisit`, keeping the original number or description. Write descriptive text in English.
- `at` is an absolute source time in seconds inside the unit, and `phrase` must be locatable in that unit's actual English listen-back recognition. Fill it in after dubbing if needed. Use a short, unique run of consecutive words, and do not map a repeated "agents" arbitrarily. If it occurs more than once, give `occurrence`, counting from 1. `edge` can be `start`, `mid` (the default), or `end`. A positive `lead` makes the picture lead the word time by that many seconds, and a negative one makes it lag. Use `kind: "page"` for page turns. Do not invent actions for speech that has none.
- `protect: true` protects the average writing speed from that point to the next anchor or the end of the unit, at most 1.25 times by default; set 1 to 2 based on the measured result. If the span between two given points cannot fit, the run stops. Silence can be added automatically at the end of a unit, up to 6 seconds per unit; beyond that, adjust the English or the split. Use `hold` to set a minimum pause after a sentence, in seconds. Prefer leaving space, and prefer shortening long English over awkward silence. Never cut off speech.
- Units with explicit anchors are not warped a second time automatically. Other units preferably reuse the English subtitles and listen-back recognition of the same version, and adjust speed only within limits when a phrase appears in both, is unique, and has matching page-turn or pen-stroke evidence. A phrase detected out of order is only flagged. Set `auto: false` in a unit to skip false positives. Without bilingual reference subtitles of the same version, build the correspondence from explicit actions and the actual listen-back recognition, and check for gaps in coverage.

## Dub, review, and deliver

When revising the same source, scope, and voice, finish the new plan first, then run `reuse` if needed. It imports valid cached takes with the same text, seed, and voice sample, reuses the scan when the source matches, and fixes the windows if the old version has sync records. Skip this line for a first version.

```bash
uv run "$DUB" reuse RUN --from-run OLD
uv run "$DUB" check RUN
uv run "$DUB" speak RUN
```

## Two review rounds

The agent reviews, corrects, and records each item. The material is in this version's working folder. Do not judge meaning from total duration, low error, or checksums, and do not generate approval notes in bulk without real evidence.

1. Read `review.json`, `sync-<token>.json`, and `pre-review-<token>.json`. Picture time is `english_start + relative frame number / 60`. Check every unit with a speech difference, numbers, ordering, page turns, abnormal duration, no match, automatic alignment, or unpaired strong pen strokes. Check every explicit action, and tell real circles, the pointer, toolbars, and the camera apart. Consider missed detections in units with no flags too. If a speed change exceeds the limit, rewrite, leave space, or rearrange; a note alone is not enough. After changing any anchor, reading, sentence split, or meaning, run `speak` again. Unchanged speech is reused.
2. For a revision, also read `fixed-windows.json` and `fixed` for each unit in the sync record. The program looks for the old version's phrases again inside the same original subtitle window, without relying on a new automatic word choice. If a word is missing, repeated, or the original word now refers to another object, check the object first, then add `replacements` to the matching unit, for example `{"180:down into groups":"grouped"}`. The key is the original subtitle number and original phrase, and the value can be a phrase object with `occurrence`. If the original word can still be located uniquely but the object has changed, the explicit mapping takes precedence, while the original word's deviation is kept as `literal_after`, listed separately under `retargeted`, and explained in the review evidence with the subtitle number and the change of reference. Report original words, rewrites, retargeted words, missing words, and re-splits in groups. Missing items do not count as zero. Always extract frames at every position that was more than two seconds off before. Correct anything over the limit or missing first. Only when it really is a static explanation or a different meaning may you write `context` with the specific subtitle numbers and evidence. When rechecking old problems, look for new ones too.
3. Write `pre-decisions-<token>.json` in the format below, replacing every placeholder value. The root `token` comes from this round's review report, and `review_hash` is `fingerprint(report)` from `scripts/action_audit.py`, where report is the complete pre-review object as read. Each key in `items` matches an item in the report. `timed` needs a real anchor, `rewritten` is for units that were rewritten and recognized again, and `context` is for a meaning confirmed against the picture. Each piece of evidence is a distinct English sentence naming the specific object and basis, at least 18 characters. Items that are not resolved stay pending.

```json
{
  "token": "<token>",
  "review_hash": "<fingerprint>",
  "items": {
    "u0001": {"result": "timed", "evidence": "The upper manager is named before the team below."}
  }
}
```

4. Recheck the displayed subtitles, chapters, how it sounds, and numbers, then run `render RUN --reviewed TOKEN` to make the review copy. Check the per-unit AAC envelopes, output frame count, audio and video lengths, and event recheck in `sync-check-<token>.json`. Event matching from five samples per second only reflects timing relative to the plan. Check `post-review-<token>.json` and every `proof-<token>-NNN.jpg`. By sheet and row, look at the left side before the action and the right side after it, and identify the actual object using the word times and subtitles. Cover the specified actions, old windows that were over the limit, and unconfirmed pen strokes, pointer moves, and page turns. If needed, go back to this version's video and extract frames or audio over a longer range.
5. If the output has an error, keep the review version, create a revision that reuses the good takes, fix it, and verify again. Write `post-decisions-<token>.json` only after every key action and its context is verified, in the same format, with the hash computed over the complete post-review object. Item keys look like `u0001-1`, the only accepted result is `observed`, and each item describes what is really on screen. A full video must go on to the [final check before delivery](workflow.md#final-check-before-delivery), including listening to the sampled clips unit by unit and verifying anomalies. A preview can run the same `render` again once the review above is done. Only a passed local verification moves files into the delivery folder. Report only confirmed results, and state the coverage and limitations.

## Comparing revisions

When the user wants to see the effect of a revision and both versions are delivered, compare actions from the same source video with the same segment boundaries. Write `examples.json` in the new version's working folder, with a `title` and a non-empty `examples` list. Replace the times, words, and titles in the example below with content verified from this video's frames and listen-back recognition. Choose representative pen strokes, readings, page turns, and static comparisons, and keep clips that did not improve or are still doubtful. Do not treat selected samples as accuracy for the whole video.

```json
{
  "title": "Team structure",
  "examples": [
    {"at": 40.8, "old": "the manager", "new": "one manager", "title": "Where the manager is", "note": "Watch the order of the dot at the top and the English words."}
  ]
}
```

`at` is an absolute source time in seconds, and `old` and `new` are the phrases actually spoken in each version. If a phrase repeats, use `{"phrase": "one manager", "occurrence": 2}`. Run this from the project root:

```bash
uv run "$(dirname "$DUB")/compare.py" RUN --from-run OLD
```

This step only checks files and reads timing records locally, and updates `compare.html` and `paired-windows.json` in the new version's working folder. The comparison page plays the two original files from relative paths, and converts by source picture when switching. The red line is the action time computed from the edit list, and the purple bar is the English word time from listen-back recognition. For when something actually appears on screen, rely on the output recheck and extracted frames. Open the comparison page in a browser, and do not move it on its own.

`paired-windows.json` uses the same reference subtitles and phrase matching for both versions. It counts only entries with the same source segment start and end, reference subtitle number, and unique phrase, and records how many seconds the midpoint of the spoken phrase falls outside the reference window. Inside the window is zero, early is negative, and late is positive. Do not compare this metric without bilingual subtitles or when no pairs are found. Low confidence, rewrites, and re-splits can leave coverage incomplete. Look at samples that got worse, and check the real action before deciding whether to redo anything.
