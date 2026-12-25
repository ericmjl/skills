# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Refine only caption edges supported by silence in the decoded final mix."""

import json
import re
from bisect import bisect_left
from pathlib import Path

from language import parse_srt
from timeline import stamp


def milliseconds(clock):
    h, m, s, ms = map(int, re.split("[:,]", clock))
    return ((h * 60 + m) * 60 + s) * 1000 + ms


def refine(rows, vad, rms, duration):
    # A 10 ms grid, with a speech edge on one side and a quiet window on the other.
    starts = sorted(round(r["start"] * 1000) for r in vad)
    ends = sorted(round(r["end"] * 1000) for r in vad)
    if not starts or not rms:
        raise ValueError("No speech in decoded mix. Inspect the final audio.")
    limit = round(duration * 1000)
    if abs(len(rms) * 10 - limit) > 100:
        raise ValueError("Decoded audio and final video clocks differ")
    times = [tuple(map(milliseconds, r["clock"].split(" --> "))) for r in rows]
    changes, review, out = [], [], []

    def edge(old, left):
        anchors = starts if left else ends
        pad = -40 if left else 60
        i = bisect_left(anchors, old - pad - 150)
        nearby = anchors[i : bisect_left(anchors, old - pad + 151)]
        if len(nearby) != 1:
            return old
        pos = round(nearby[0] / 10)
        before, after = rms[max(0, pos - 6) : pos], rms[pos : pos + 6]
        quiet, voice = (before, after) if left else (after, before)
        if not voice or max(voice) < 0.0035 or not quiet or max(quiet) >= 0.0035:
            return old
        return max(0, min(limit, nearby[0] + pad))

    previous = 0
    for i, (row, (a, b)) in enumerate(zip(rows, times)):
        start, end = edge(a, True), edge(b, False)
        ceiling = times[i + 1][0] if i + 1 < len(rows) else limit
        if start < previous or end > ceiling or end - start < min(b - a, 350):
            if (start, end) != (a, b):
                review.append(dict(id=row["id"], reason="Insufficient room between cues"))
            start, end = a, b
        if not 0 <= previous <= start < end <= ceiling:
            raise ValueError("Invalid calibration at cue " + str(row["id"]))
        if (a, b) != (start, end):
            changes.append(dict(id=row["id"], before=[a, b], after=[start, end]))
        if not any(v >= 0.0035 for v in rms[start // 10 : (end + 9) // 10]):
            review.append(dict(id=row["id"], reason="No clear energy in cue"))
        previous = end
        out.append(f"{row['id']}\n{stamp(start)} --> {stamp(end)}\n{row['source']}\n\n")
    return "".join(out), dict(
        source="final.mp4",
        method="10ms RMS",
        max_shift_ms=150,
        cues=len(rows),
        changed=len(changes),
        changes=changes,
        review=review,
    )


def apply(vad, rms):
    report = json.loads(Path("report.json").read_text())
    rows = parse_srt(Path("final.srt"), report["duration"])
    text, audit = refine(rows, vad, rms, report["duration"])
    Path("timing.json").write_text(json.dumps(audit, indent=2))
    Path("final.srt").write_text(text)
    report["calibration"] = {k: v for k, v in audit.items() if k not in ("changes", "review")}
    report["calibration"]["review_count"] = len(audit["review"])
    Path("report.json").write_text(json.dumps(report, indent=2))
