# Review and revisions

Open the HTML in a local browser. Keep it beside the MP4 and preserve the
relative path to the originals. The page embeds its styles, scripts, markers
and caption text. It reads media from disk. If the browser cannot decode an
original, make a local H.264/AAC proxy with the same clock and update the
source path in a new copy of the marker file.

Click a marker in the list or strip. Playback begins with two seconds of
context. Adjust padding, turn on Loop and switch between Play original and
Play cut. For a custom loop, set A during playback, then set B later.
Changing markers or switching versions clears the custom bounds.

Use the arrow keys for previous and next, L for loop, A and B for bounds,
Y for approve and N for reject. Shortcuts pause while typing or using native
video controls. Export JSON before moving files or changing browsers.
Local storage can be unavailable for local files. Import replaces decisions
only for the same revision.

## Build a page for an existing cut

From the skill directory, run this with a video that has no sibling HTML yet.

```bash
uv run scripts/review_page.py final/lesson.mp4 final/lesson.markers.json
```

```json
{"markers":[{"id":"take-1","type":"retake","start":8.5,"end":8.5,
 "reason":"The second take corrects the year.","before":"In 2018","after":"In 2019",
 "source":"../raw/lesson.mov","sourceStart":8.5,"sourceEnd":12.6}]}
```

Use unique string IDs, one-line reasons and plain text. Times are seconds.
`start` and `end` refer to the cut. A deletion has zero duration there.
`source` is a relative filename. Use `sourceStart` and `sourceEnd` for the
original interval. For a silence or join, give the surrounding words. For a
replacement, give the old and new text. Either snippet may be empty at an edge.
Types are `retake`, `silence`, `join`, `reorder`, `subtitle`, `dub`, `meta`, `command`, `highlight` and `layout`.
For a layout marker, set `layout` to the current view and list the available
views in `options`. See [Edit simultaneous recordings](multitrack.md) for
the view names and how to render approved choices.
An optional top-level `captions` array uses the cue format in [Editing files](editing.md).

Delivery derives markers from the EDL, recording order and subtitle changes.
For additional edits such as a correction to a translated line, put an array
of markers in the assembly's `extra.json` before delivery. For subtitle fixes
use the same MP4 with the earlier timing and text as the original.

## Apply feedback

From the skill directory, import the export for the latest delivered cut.

```bash
uv run scripts/talk.py apply-review "$PROJECT" --decisions exported.json
```

The command checks the revision against the delivered MP4 and marker data,
then verifies every marker ID in order. It writes `review_decisions.json`
in the current assembly directory and prints the path. Each decision includes
the original marker, status and note. A repeat import archives the previous
record. The cut stays unchanged. Read the record before revising the edit.
If the revision differs, locate the matching export before proceeding.

The browser exports this format.


```json
{"revision":"digest from the page","decisions":[{"id":"take-1","status":"rejected","note":"Keep the first take."}]}
```

Import the export into the matching page to verify its revision and ordered IDs.
Match each ID to the sibling markers JSON. Keep approved edits, leave pending
items open and read notes even on approved edits. For rejected removals,
restore the source range by revising `remove` and its reasons. Protect the
range if silence trimming would remove it again. Restore a skipped recording
by clearing `skip`. Revise order, subtitle text or dub units at their source.
Ask about conflicting instructions. Rerender affected files, repeat checks
and deliver a new version. Keep the export with the previous cut.
