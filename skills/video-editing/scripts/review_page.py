# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Generate an offline review page beside a video."""

import argparse
import hashlib
import json
import math
from pathlib import Path
from urllib.parse import quote

from backend import atom, read
from calibrate import milliseconds
from language import parse_srt, write_text
from timeline import FPS

TYPES = [
    "retake",
    "silence",
    "reorder",
    "subtitle",
    "dub",
    "join",
    "meta",
    "command",
    "highlight",
    "layout",
]


def revision_data(video, data, media_path=None):
    payload = json.dumps(dict(data, video=quote(video.name)), ensure_ascii=False, allow_nan=False)
    with (media_path or video).open("rb") as stream:
        identity = hashlib.file_digest(stream, "sha256").hexdigest()
    revision = hashlib.sha256((identity + payload).encode()).hexdigest()
    return payload, revision


def page(video, data, media_path=None):
    from media import probe

    duration = float(probe((media_path or video).resolve())["format"]["duration"])
    ids = set()
    for m in data["markers"]:
        if (
            m["type"] not in TYPES
            or m["id"] in ids
            or not all(
                isinstance(m[k], str) and (m[k].strip() or k in ("before", "after"))
                for k in ("id", "reason", "before", "after", "source")
            )
        ):
            raise ValueError("Invalid marker or duplicate ID")
        if m["type"] == "layout" and (
            not isinstance(m.get("options"), list)
            or m.get("layout") not in m["options"]
            or any(name not in ("camera", "screen", "pip", "side-by-side") for name in m["options"])
        ):
            raise ValueError("Specify the current layout and available options")
        ids.add(m["id"])
        for a, b in (("start", "end"), ("sourceStart", "sourceEnd")):
            if (
                not all(type(m[k]) in (float, int) and math.isfinite(m[k]) for k in (a, b))
                or not 0 <= m[a] <= m[b]
            ):
                raise ValueError("Invalid marker interval")
        if m["end"] > duration + 0.001:
            raise ValueError("Marker beyond the end of the cut")
        path = Path(m["source"])
        if path.is_absolute() or "\\" in m["source"] or ":" in m["source"]:
            raise ValueError("Use a relative media path")
    for m in data["markers"]:
        if any(target not in ids or target == m["id"] for target in m.get("links", [])):
            raise ValueError("Unknown directive link")
    payload, revision = revision_data(video, data, media_path)
    template = (Path(__file__).resolve().parents[1] / "references/review.html").read_text()
    return template.replace("REVISION_ID", revision).replace(
        "REVIEW_DATA", payload.replace("<", "\\u003c")
    )


def build(session, d, rows, base):
    from bisect import bisect_left
    from talk import key
    from directives import link

    markers = []
    offset = 0
    paths = session.sources()
    natural = sorted(paths, key=key)
    retained = []
    for path in paths:
        segment = read(session.paths(path)[0] / "edl.json")
        retained.extend(
            [(offset / FPS + (w["start"] + w["end"]) / 2, w["text"]) for w in segment["words"]]
        )
        offset += segment["frames"]
    positions = [t for t, text in retained]
    offset = 0
    for index, p in enumerate(paths):
        folder = session.paths(p)[0]
        decision = read(folder / "decisions.json")
        edl = read(folder / "edl.json")

        length = edl["source_frames"]
        source = (
            "../rough_cut/_data/" + p.name + "/original.mp4"
            if session.tracks() and session.state(p).get("proxy")
            else "../raw/" + p.name
        )

        def add(kind, at, a, b, reason, left=None):
            pos = bisect_left(positions, at)
            markers.append(
                dict(
                    id=f"f{index + 1}-{len(markers) + 1}",
                    type=kind,
                    start=at,
                    end=at,
                    source=source,
                    sourceStart=a / FPS,
                    sourceEnd=b / FPS,
                    reason=reason,
                    before=left
                    if left is not None
                    else " ".join(text for t, text in retained[max(0, pos - 90) : pos])[-90:],
                    after=" ".join(text for t, text in retained[pos : pos + 90])[:90],
                )
            )

        if decision["skip"]:
            add(
                "retake",
                offset / FPS,
                0,
                length,
                " ".join(decision["notes"]),
                read(folder / "transcript_b.json")["text"][:90],
            )
            link(markers, folder, edl, offset, source)
            continue
        first = edl["clips"][0]["f0"]
        if offset or natural[index] != p:
            moved = natural[index] != p
            add(
                "reorder" if moved else "join",
                offset / FPS,
                first,
                first,
                decision.get("order_reason")
                or (
                    f"Moved {p.name} to position {index + 1}."
                    if moved
                    else "Join the next recording in sequence."
                ),
            )

        ranges = [
            (round(a * FPS), round(b * FPS), why)
            for (a, b), why in zip(decision["remove"], decision["remove_reasons"], strict=True)
        ]
        cursor = 0
        for c in edl["clips"] + [dict(f0=length, f1=length, dst=edl["frames"])]:
            stop = c["f0"]
            at = (offset + c["dst"]) / FPS
            for a, b, why in sorted(ranges):
                if b <= cursor or a >= stop:
                    continue
                if cursor < a:
                    add("silence", at, cursor, a, "Trim the pause outside protected speech.")
                lost = " ".join(
                    w["text"]
                    for w in read(folder / "transcript_b.json")["words"]
                    if a <= (w["start"] + w["end"]) * FPS / 2 < b
                )
                add("retake", at, max(cursor, a), min(b, stop), why, lost[:90] or None)
                cursor = min(b, stop)
            if cursor < stop:
                add("silence", at, cursor, stop, "Trim the pause outside protected speech.")
            cursor = c["f1"]
        link(markers, folder, edl, offset, source)
        if session.tracks():
            plan = read(folder / "layout.json")
            previous = ""
            for shot in plan["shots"]:
                a, b = shot["intervals"][0][0], shot["intervals"][-1][1]
                add("layout", (offset + shot["start"]) / FPS, a, b, shot["reason"], previous)
                previous = shot["layout"]
                markers[-1].update(
                    end=(offset + shot["end"]) / FPS,
                    after=previous,
                    layout=previous,
                    options=plan["options"],
                    frame=shot["start"],
                )
                for marker in markers:
                    note = marker.get("directive")
                    if note and note["id"] == shot.get("directive"):
                        note["applied"] = True
                        marker["links"].append(markers[-1]["id"])
        offset += edl["frames"]
    changes = {v["id"]: v for v in read(d / "timing.json")["changes"]}
    original = parse_srt(d / "original.srt", offset / FPS)
    for old, row in zip(original, rows, strict=True):
        change = changes.get(row["id"])
        if change or old != row:
            a, b = [milliseconds(t) / 1000 for t in row["clock"].split(" --> ")]
            x, y = (
                [v / 1000 for v in change["before"]]
                if change
                else [milliseconds(t) / 1000 for t in old["clock"].split(" --> ")]
            )
            markers.append(
                dict(
                    id=f"cue-{row['id']}",
                    type="subtitle",
                    start=a,
                    end=b,
                    source=base + ".mp4",
                    sourceStart=x,
                    sourceEnd=y,
                    before=old["source"],
                    after=row["source"],
                    reason="Proofread caption text or timing."
                    if old != row
                    else "Align caption with audible speech.",
                )
            )
    if (d / "extra.json").exists():
        extra = read(d / "extra.json")
        if any(m["type"] == "layout" for m in extra):
            raise ValueError("Edit layouts through decisions.json instead of extra.json")
        markers.extend(extra)
    data = dict(
        markers=sorted(markers, key=lambda m: m["start"]),
        captions=read(d / "translations.json")["cues"],
    )
    atom(d / "markers.json", data)
    html = page(Path(base + ".mp4"), data, d / "final.mp4")
    write_text(d / "review.html", html)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("video", type=Path)
    cli.add_argument("markers", type=Path)
    args = cli.parse_args()
    html = page(args.video, read(args.markers))
    target = args.video.with_suffix(".html")
    with target.open("x") as out:
        out.write(html)
    print(target)


if __name__ == "__main__":
    main()
