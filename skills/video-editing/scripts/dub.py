# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow"]
# ///
"""Scan screen actions or render a separate English dub for review."""

import argparse
import hashlib
import json
import os
import subprocess
import wave
from pathlib import Path

import action_audit
import cues
import english
import review_page
import screen
import screen_sync as sync
import worker
from backend import atom, command, read, transcribe, workspace
from language import parse_srt


def take(spec, profile, name):
    spoken = english.spoken_text(spec["spoken"])
    if not spoken or not spec["display"].strip():
        raise ValueError("Supply spoken and display text")
    request = dict(profile=profile, spoken=spoken, seed=spec.get("seed", 212), language="en")
    path = Path(name + ".wav")
    with path.open("xb") as output:
        subprocess.run(command("TTS"), input=json.dumps(request).encode(), stdout=output, check=True)
    with wave.open(str(path)) as wav:
        if wav.getparams()[:3] != (1, 2, 24000) or wav.getnframes() < 12000:
            raise ValueError("Expected at least half a second of mono 24 kHz PCM16")
        samples = wav.getnframes()
    segments = transcribe(path, "en", "")
    result = dict(
        samples=samples,
        rate=24000,
        words=[w for s in segments for w in s["words"]],
        transcript=" ".join(s["text"] for s in segments),
    )
    return dict(id=name, spoken=spoken, display=spec["display"], start=spec["start"]), result


def render(src, plan, scan):
    profile = read(Path(os.environ["VIDEO_EDIT_VOICE_PROFILE"]))
    if not profile.get("id") or not profile.get("revision") or plan["profile"] != profile:
        raise ValueError("Check the approved voice profile and revision")
    if (
        set(profile) != {"id", "revision"}
        or not plan.get("action_review")
        or not plan.get("screen_sync")
    ):
        raise ValueError("Use only a profile ID and revision. Enable screen sync and action review.")
    action_audit.contract(plan)
    specs = plan["units"]
    times = [s["start"] for s in specs] + [scan["stop"]]
    if not specs or times[0] != scan["first"] or any(y - x < 1 / 60 for x, y in zip(times, times[1:])):
        raise ValueError("Check source order and preview boundaries")
    detected = sync.events(scan)
    refs = sync.references(src)
    units, results, timing = [], [], []
    for i, s in enumerate(specs):
        if not s["reason"].strip() or not s["before"].strip():
            raise ValueError("Include source text and a reason for each dub marker")
        unit, result = take(s, profile, f"u{i + 1:04d}")
        units.append(unit)
        results.append(result)
        a, b = times[i : i + 2]
        timing.append(
            sync.retime(
                unit,
                result,
                s,
                b,
                [e for e in detected if a <= e["at"] < b],
                [r for r in refs if a <= r[1] and r[2] <= b],
            )
        )
        atom(Path(unit["id"] + ".json"), result)
    action_audit.contract(plan, results)
    rows, srt = cues.draft(units, results, timing)
    action_audit.check_captions(srt, dict(timeline=rows))
    Path("output.srt").write_text(srt)
    atom(Path("review.json"), dict(timeline=rows, timing=timing, plan=plan))
    if any("speed" in t["flags"] for t in timing):
        raise ValueError("Extreme screen speed. Revise the anchors or wording.")
    Path("source.mp4").symlink_to(src)
    chunks = [
        dict(
            id=r["id"],
            start=r["source_start"],
            samples=r["samples"],
            frames=t["frames"],
            knots=t["knots"],
            hold_frames=t["hold_frames"],
        )
        for r, t in zip(rows, timing)
    ]
    request = dict(units=chunks, stop=plan.get("stop"), key=scan["source_hash"])
    atom(Path("request.json"), request)
    frames = worker.assemble(chunks, times[-1])
    atom(
        Path("assembly.json"), dict(frames=frames, source_duration=scan["duration"], key=request["key"])
    )
    worker.finish(request)
    observed = screen.scan("output.mp4", 0, None)
    observed["audio_check"] = screen.audio_check()
    quality = sync.compare(dict(units=timing, source_hash=request["key"]), observed, scan)
    atom(Path("sync-check.json"), quality)
    if quality["audio"]["failed"]:
        raise ValueError("Check decoded audio alignment")
    markers = []
    for i, r in enumerate(rows):
        a, b = times[i : i + 2]
        markers.append(
            dict(
                id=r["id"],
                type="dub",
                start=r["english_start"],
                end=r["english_end"],
                reason=specs[i]["reason"],
                before=specs[i]["before"],
                after=r["display"],
                source=os.path.relpath(src),
                sourceStart=a,
                sourceEnd=b,
            )
        )
    data = dict(markers=markers, captions=parse_srt(Path("output.srt"), frames / 60))
    for caption in data["captions"]:
        caption["en"] = caption["source"]
    atom(Path("markers.json"), data)
    Path("output.html").write_text(review_page.page(Path("output.mp4"), data))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["scan", "render"])
    cli.add_argument("video", type=Path)
    cli.add_argument("folder", type=Path, help="New directory for this run")
    cli.add_argument("--plan", type=Path, required=True)
    args = cli.parse_args()
    src = args.video.resolve(strict=True)
    plan = read(args.plan)
    first, stop = plan.get("first", 0), plan.get("stop")
    with src.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    args.folder.mkdir(parents=True, exist_ok=False)
    with workspace(args.folder):
        scan = screen.scan(str(src), first, stop, True)
        if stop is not None and stop > scan["duration"] + 0.001:
            raise ValueError("Preview exceeds source")
        scan["source_hash"] = digest
        atom(Path("screen.json"), scan)
        atom(Path("events.json"), sync.events(scan))
        if args.action == "render":
            if plan["source_hash"] != digest:
                raise ValueError("Review the scan for the current video")
            try:
                render(src, plan, scan)
            finally:
                for file in ("source.mp4", "mono.wav", "master.wav", "picture.h264"):
                    Path(file).unlink(missing_ok=True)
    print(args.folder)


if __name__ == "__main__":
    os.umask(0o077)
    main()
