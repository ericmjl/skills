# Edit simultaneous recordings

Put the microphone recording, camera footage and screen capture from one
take in `raw/`. Run the usual commands with the microphone filename.
Cut ranges, spoken directions and live logs use seconds
from the start of that recording.

```bash
uv run "$TOOL" status "$PROJECT"
uv run "$TOOL" next "$PROJECT" --language auto
# Check sync.json, directives.json and decisions.json before marking the edit reviewed.
uv run "$TOOL" render "$PROJECT" --file mic.wav
```

## Choose the sources

For example, save this as `multitrack.json` in the project root.

```json
{
  "voice": "mic.wav",
  "videos": [
    {"file": "headshot.mov", "role": "camera"},
    {"file": "screen.mp4", "role": "screen"},
    {"file": "display2.mkv", "role": "screen", "offset": -0.4, "drift_ppm": 80}
  ],
  "clap": true,
  "minimum": 3,
  "corner": "bottom-right",
  "size": 0.28,
  "crossfade": 0.15,
  "denoise": false
}
```

List one audio file and as many videos as you need. Each file must be an
ordinary file directly inside `raw/`. The editor uses the first video stream
and the first audio stream of each video. Only the voice recording goes to
the speech recognizer and the final mix. Keep the sound from the other
devices for sync. If a device recorded no sound, supply its offset.

Without a manifest, the editor looks for one WAV, FLAC, M4A, MP3, AAC or AIFF
file whose name contains `voice`, `mic` or `audio`. It checks MOV, MP4, M4V
and MKV names for `cam`, `headshot` or `face` and for `screen` or `display`.
Matching ignores case and includes names such as `camera` and `screencast`.
Use the manifest to resolve ambiguous names or select a subset of files.
With no matching audio file, the usual single-file or segmented workflow
applies. An existing `order.json` also keeps the segmented workflow.
You can force that mode with `{"mode":"segments"}` in `multitrack.json`.

## Check sync before editing

Open `rough_cut/_data/mic.wav/sync.json`. Substitute your voice filename
throughout. The file names the `voice` and lists the `videos` in manifest
order. Each entry includes `file`, `role` and the following measurements.

```json
{"file":"headshot.mov","role":"camera","method":"correlation",
 "offset":-0.4,"drift_ppm":80,"confidence":0.83,"anchors":10}
```

Convert a video timestamp to voice seconds with
`offset + video_seconds * (1 + drift_ppm / 1000000)`. A camera that started
400 ms before the microphone has offset −0.4. Positive drift stretches
picture time. Check the mouth or a visible clap near both ends of the take.
A single drift rate cannot correct a paused recorder or a clock jump.

The editor compares short excerpts of scratch audio with the microphone
signal by normalized cross-correlation. It fits a line through the matching
times and counts consistent matches as `anchors`. Confidence ranges from
zero to one. Repeated peaks and conflicting matches lower the score.
Use this score to decide which recordings to check first.

If correlation fails, optional `clap` mode compares the largest spike in
each file. Check that both spikes came from the same clap. This method has
one anchor, confidence 0.2 and zero estimated drift. With no usable match,
the method is `unresolved` and rendering stops. Set `offset` in seconds in
the manifest to override sync. The `manual` method uses `drift_ppm` if given,
otherwise zero. Confidence is null for a manual setting. After changing
the manifest or a recording, run `next` again and compare archived decisions
with the new analysis.

## Check the picture

Each video follows the same 60 fps EDL as the voice. Outside a recording's
coverage the editor holds its first or last frame. Trim those edges or
choose another view. Optional `denoise` reduces steady noise in the voice.
The usual join step normalizes the complete mix.

Open `layout.json` beside `sync.json`. The plan lists the available `options`,
the EDL `clips`, the inset `corner` and `size`, and the `minimum` and
`crossfade` durations in frames. Each entry in `shots` covers cut frames
from `start` up to but excluding `end`. Its `intervals` list gives the
corresponding pairs of source frames on the voice clock. A shot can span
several cuts. Check the selected `camera` and `screen` filenames, `layout`,
`reason`, retained `text`, `instructions` and screen `activity`.

The editor considers cuts and utterance boundaries for switches. The
minimum shot lasts three seconds by default, or the whole cut if shorter.
Set `minimum` in seconds from 0.25 to 120. A crossfade lasts zero seconds
by default and can last up to half the minimum. It blends simultaneous
views without moving any words.

The first camera and the most active screen supply the pictures. Activity
is the largest fraction of changed pixels between samples taken twice a
second. A configured text provider receives the transcript excerpts,
activity scores and instructions. Without a valid reply, the editor favors
`camera` for direct address, `screen` for code or slides, `pip` for screen
activity and `side-by-side` for comparisons. With both views available,
“Show the screen here” selects the screen for the shot containing the next
passage. The instruction itself stays out of the cut.

For `pip`, the camera covers 28% of the screen width by default. Set
`size` from 0.1 to 0.6 and choose `top-left`, `top-right`, `bottom-left`
or `bottom-right`. Side-by-side places the camera on the left.

## Revise a shot

Follow the usual prejoin, join, localization and delivery steps. Keep
`rough_cut/` beside `final/`. **Play original** uses an uncut preview,
`original.mp4`, with the voice and first camera or, if unavailable, first
screen. A layout marker covers one shot. Choose a replacement in **Layout**
to approve it, or reject the shot and leave a note. The page plays the
delivered cut until you render a revision.

An exported decision can look like this.

```json
{"id":"f1-3","status":"approved","note":"Keep the slide visible.","layout":"pip"}
```

```bash
uv run "$TOOL" apply-review "$PROJECT" --decisions exported.json
# Check review_decisions.json in the assembly directory.
uv run "$TOOL" use-layouts "$PROJECT"
uv run "$TOOL" render "$PROJECT" --file mic.wav
```

The import records feedback only. The second command copies approved
layouts to `decisions.json`, keyed by the marker's cut frame. Resolve
rejections and pending choices yourself. To select a different screen,
edit the corresponding entry, for example
`"layouts":{"180":{"layout":"pip","screen":"display2.mkv"}}`. You can also
specify `camera`. Keep `layout_clips` equal to the plan's `clips`. If you
change the cuts, remove both fields and review the new shots before
reapplying choices. Repeat verification and deliver under a fresh suffix.

Run the synthetic test from the skill directory with a new output folder.

```bash
uv run examples/test_multitrack.py /tmp/simultaneous-take
```
