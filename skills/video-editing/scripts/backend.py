# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy"]
# ///
"""Local signal measurements and configurable speech commands."""

import contextlib
import json
import os
import re
import shlex
import subprocess
import uuid
from pathlib import Path

import llm


def read(path):
    path = Path(path)
    if path.is_symlink():
        raise ValueError("Unexpected linked input")
    return json.loads(path.read_text())


def atom(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_name(".tmp-" + uuid.uuid4().hex)
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    os.replace(tmp, path)


@contextlib.contextmanager
def workspace(path):
    old = Path.cwd()
    try:
        os.chdir(path)
        yield
    finally:
        os.chdir(old)


def command(key, *args):
    program = os.environ.get("VIDEO_EDIT_" + key + "_BACKEND")
    if not program:
        raise ValueError("Configure VIDEO_EDIT_" + key + "_BACKEND with a speech executable")
    cmd = [program, *args]
    host = os.getenv("VIDEO_EDIT_GPU_HOST")
    if host:
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", host):
            raise ValueError("Use an SSH host alias")
        return ["ssh", "-oBatchMode=yes", "-oConnectTimeout=12", host, shlex.join(cmd)]
    return cmd


def audio(path):
    return subprocess.check_output(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-i",
            str(path),
            "-map",
            "0:a:0",
            "-af",
            "aresample=16000:async=1:first_pts=0",
            "-ac",
            "1",
            "-f",
            "s16le",
            "-",
        ]
    )


def energy(path):
    import numpy as np

    samples = np.frombuffer(audio(path), dtype="<i2")
    grid = samples[: len(samples) // 160 * 160].reshape(-1, 160)
    rms = np.sqrt(np.mean((grid.astype("float32") / 32768) ** 2, axis=1))
    spans = []
    for i in np.flatnonzero(rms > 0.0035).tolist():
        if spans and i / 100 - spans[-1]["end"] <= 0.35:
            spans[-1]["end"] = (i + 1) / 100
        else:
            spans.append(dict(start=i / 100, end=(i + 1) / 100))
    return spans, rms.tolist()


def transcribe(path, lang, prompt, key="ASR"):
    pcm = audio(path)
    rows = json.loads(subprocess.check_output(command(key, lang, prompt), input=pcm))
    if not isinstance(rows, list) or (not rows and key != "ASR"):
        raise ValueError("Expected nonempty ASR segments")
    last = 0
    for row in rows:
        if (
            not row["text"].strip()
            or not row["words"]
            or not 0 <= row["start"] < row["end"] <= len(pcm) / 32000 + 0.15
        ):
            raise ValueError("Invalid speech segment")
        for w in row["words"]:
            if not w["word"].strip() or not last <= w["start"] < w["end"] <= len(pcm) / 32000 + 0.15:
                raise ValueError("Invalid word timing")
            last = w["start"]
    return rows


def recognize(path, d, prompt, lang):
    first = transcribe(path, lang, prompt)
    if not first:
        atom(d / "transcript_a.json", [])
        atom(d / "transcript_b.json", dict(text="", words=[]))
        atom(d / "vad.json", energy(path)[0])
        atom(d / "proposal.json", dict(warning="No words. Inspect before skipping or transcribe again."))
        return
    second = (
        transcribe(path, lang, prompt, "ASR_SECOND")
        if os.getenv("VIDEO_EDIT_ASR_SECOND_BACKEND")
        else first
    )
    aligned = dict(
        text=" ".join(s["text"] for s in second),
        words=[dict(start=w["start"], end=w["end"], text=w["word"]) for s in second for w in s["words"]],
    )
    vad, levels = energy(path)
    atom(d / "vad.json", vad)
    atom(d / "transcript_a.json", first)
    atom(d / "transcript_b.json", aligned)
    pattern = r"重[来來录錄]|重新[说說]|再[说說]一遍|\b(start over|let me try again|say that again|one more take|scratch that)\b"
    flags = []
    previous = ""
    for s in first:
        text = re.sub(r"\W", "", s["text"].casefold())
        if re.search(pattern, s["text"], re.I) or (len(text) >= 6 and text[:6] == previous[:6]):
            flags.append(dict(start=s["start"], end=s["end"], text=s["text"]))
        previous = text
    from timeline import timeline

    edl = timeline(vad, aligned, first, {}, round(len(levels) * 0.6))
    atom(d / "proposal.json", dict(candidates=flags, clips=edl["clips"], suggestion=llm.propose(first)))
