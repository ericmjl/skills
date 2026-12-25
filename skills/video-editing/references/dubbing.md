# Optional English dub

Use this stage only when the speaker has authorized the voice and the user
has requested a dub. Work from the chosen finished cut and matching subtitles.
A preview stays within the requested source interval. Keep every run in a new
directory outside `raw/` and `final/`.

Configure the [speech backends](backends.md). Set `VIDEO_EDIT_VOICE_PROFILE`
to the absolute path of a private JSON file containing just the approved
`id` and `revision` strings. Verify the reference checksum and transcript with
the voice library before the first run. Keep the same profile for revisions.

From the skill directory, start with a plan such as `{"first":0,"stop":4}`.
Omit both fields for a full cut.

```bash
uv run scripts/dub.py scan "$VIDEO" "$SCAN" --plan "$PLAN"
```

Read `overview.jpg`, `screen.json` and `events.json`. At five samples per
second, the scan can miss a fast pointer or mistake a toolbar for ink.
Inspect the actual frames. Copy the source hash into the plan and fill in
one unit per idea. Each unit ends at the next start or the selected end.

```json
{
  "first":0,"stop":4,"source_hash":"replace with the scan digest",
  "profile":{"id":"speaker-a","revision":"1"},
  "screen_sync":true,"action_review":true,
  "units":[{"start":0,"before":"看左边的轴。","reason":"Name the axis as the pointer reaches it.",
    "spoken":"Look at the left axis.","display":"Look at the left axis.","seed":212,
    "anchors":[{"at":2.1,"kind":"pointer","phrase":"left axis","edge":"mid","protect":true}]}]
}
```

Keep source order. Say a bilingual restatement once while retaining any
added example, limitation or correction. Use written notation in `display`
and pronounce formulas explicitly in `spoken`. Check numbers and negations.
Bind a distinctive phrase to each important page turn, pen stroke or pointer.
Use absolute source seconds and a one-based `occurrence` for repeated phrases.
For easily confused objects, add `actions` with an `object` description and
an ordered `sequence` of phrases. Inside `actions`, use `bindings` for required anchor phrases
and `exclude` for phrases that belong later.

Protected writing defaults to at most 1.25 times normal speed. Use `hold`
for a short pause at the end of a unit, up to six seconds. Change the phrasing
or split when speech and action cannot fit. Keep every spoken word intact.

```bash
uv run scripts/dub.py render "$VIDEO" "$RUN" --plan "$PLAN"
```

Check each WAV against its recognized words, `review.json`, the caption
timings and the source. Then check `sync-check.json` and listen to the
encoded MP4 around every flagged action, the opening, closing, numbers,
pauses and rapid changes. Compare the frames before and after each action
with the phrase in `output.html`. Check loudness in `report.json` against
the same limits as the original cut. Record what you heard and saw. If
anything is wrong, preserve this run and revise the plan in a new run.
Keep the original three tracks on the original clock. The dub has its own
English SRT and markers. It changes picture timing without altering lip movements.
