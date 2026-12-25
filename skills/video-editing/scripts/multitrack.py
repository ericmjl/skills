# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy"]
# ///
"""Resolve simultaneous recordings and map each local clock to voice seconds."""

import math
import re
import subprocess
from pathlib import Path

import numpy as np

from backend import atom, read
from media import probe, run

AUDIO = {".wav", ".flac", ".m4a", ".mp3", ".aac", ".aiff"}
RATE = 2000
CORNERS = {"top-left", "top-right", "bottom-left", "bottom-right"}


def project(raw, extensions):
    path = raw.parent / "multitrack.json"
    if path.is_symlink():
        raise ValueError("Use an ordinary multitrack.json")
    if path.exists():
        config = read(path)
        if config == {"mode": "segments"}:
            return None
    else:
        files = sorted(
            p
            for p in raw.iterdir()
            if not p.name.startswith(".") and not p.is_symlink() and p.is_file()
        )
        voices = [
            p.name
            for p in files
            if p.suffix.lower() in AUDIO and re.search("voice|mic|audio", p.stem, re.I)
        ]
        videos = [p for p in files if p.suffix.lower() in extensions]
        if not voices or not videos or (raw.parent / "rough_cut/_data/order.json").exists():
            return None
        tracks = []
        for p in videos:
            camera = bool(re.search("cam|headshot|face", p.stem, re.I))
            screen = bool(re.search("screen|display", p.stem, re.I))
            if camera == screen or len(voices) != 1:
                raise ValueError("Ambiguous recording names. Specify multitrack.json or mode segments.")
            tracks.append(dict(file=p.name, role="camera" if camera else "screen"))
        config = dict(voice=voices[0], videos=tracks)
    videos = config["videos"]
    names = [config["voice"], *(v["file"] for v in videos)]
    if not videos or len(set(names)) != len(names):
        raise ValueError("List a voice recording and distinct video files")
    for i, name in enumerate(names):
        if (
            Path(name).name != name
            or name.startswith(".")
            or (raw / name).is_symlink()
            or not (raw / name).is_file()
            or Path(name).suffix.lower() not in (extensions if i else AUDIO)
        ):
            raise ValueError(f"Expected an ordinary recording in raw/: {name}")
    for v in videos:
        if (
            v["role"] not in ("camera", "screen")
            or not math.isfinite(v.get("offset", 0))
            or not -10000 <= v.get("drift_ppm", 0) <= 10000
            or ("drift_ppm" in v and "offset" not in v)
        ):
            raise ValueError("Check video role, offset and drift_ppm")
    if (
        config.get("corner", "bottom-right") not in CORNERS
        or not 0.1 <= config.get("size", 0.28) <= 0.6
        or not 0.25 <= config.get("minimum", 3) <= 120
        or not 0 <= config.get("crossfade", 0) <= config.get("minimum", 3) / 2
    ):
        raise ValueError("Check corner, size, minimum and crossfade")
    return config


def signal(path):
    pcm = subprocess.check_output(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-i",
            path,
            "-map",
            "0:a:0",
            "-af",
            f"aresample={RATE}:async=1:first_pts=0",
            "-ac",
            "1",
            "-f",
            "f32le",
            "-",
        ]
    )
    return np.frombuffer(pcm, "<f4")


def match(reference, sample):
    """Normalized sliding correlation, with a penalty for repeated peaks."""
    n = len(sample)
    sample = sample.astype(float) - sample.mean()
    size = 1 << (len(reference) + n - 1).bit_length()
    sums = np.cumsum(np.r_[0.0, reference.astype(float) ** 2])
    power = (sums[n:] - sums[:-n]).clip(0) * np.dot(sample, sample)
    conv = np.fft.irfft(
        np.fft.rfft(reference.astype(float), size) * np.fft.rfft(sample[::-1], size), size
    )
    scores = abs(conv[n - 1 : len(reference)]) / np.maximum(1e-10, np.sqrt(power))
    scores[power < 1e-14] = 0
    pos = int(scores.argmax())
    best = float(scores[pos])
    scores[max(0, pos - 40) : pos + 41] = 0
    return pos, min(1.0, best, 5 * max(0.0, best - float(scores.max())))


def estimate(voice, scratch, clap=False):
    # Search long recordings at 500 Hz. Low-pass before decimation so arbitrary
    # sub-frame shifts still correlate. Refine each candidate at 2 kHz.
    def coarse_signal(samples):
        if step == 1:
            return np.diff(samples, n=2)
        kernel = np.sinc(np.arange(-24, 25) * 0.2) * np.hanning(49)
        return np.diff(np.convolve(samples, kernel, "same")[::step], n=2)

    width = min(RATE, min(len(voice), len(scratch)) // 4)
    points = []
    if width >= 400:
        reference = np.diff(voice, n=2)
        step = 1 if len(voice) < 120 * RATE else 4
        search = coarse_signal(voice) if step > 1 else reference
        for start in np.linspace(0, len(scratch) - width, 13, dtype=int).tolist():
            sample = scratch[start : start + width]
            if np.std(sample) < 1e-6:
                continue
            filtered = np.diff(sample, n=2)
            coarse, quality = match(search, coarse_signal(sample))
            left = max(0, coarse * step - 100)
            pos, score = match(reference[left : coarse * step + width + 100], filtered)
            if quality > 0.16 and score > 0.16:
                points.append(((start + width / 2) / RATE, (left + pos - start) / RATE, score))
    # Fit the largest set of mutually consistent lags. Ignore isolated false matches.
    models = [(0.0, y) for x, y, s in points]
    for x, y, s in points:
        for t, z, q in points:
            if t - x >= 2 and abs(z - y) <= 0.01 * (t - x):
                slope = (z - y) / (t - x)
                models.append((slope, y - slope * x))

    def inliers(model):
        a, b = model
        return [p for p in points if abs(p[1] - a * p[0] - b) < 0.004]

    good = max(
        map(inliers, models), key=lambda group: (len(group), sum(p[2] for p in group)), default=[]
    )
    if len(good) >= 3:
        times, lags, scores = np.array(good).T
        slope, offset = np.polyfit(times, lags, 1) if np.ptp(times) >= 2 else (0, np.median(lags))
        confidence = float(np.median(scores)) * len(good) / len(points)
        return dict(
            method="correlation",
            offset=float(offset),
            drift_ppm=float(slope * 1e6),
            confidence=round(confidence, 4),
            anchors=len(good),
        )
    if clap and all(len(x) and abs(x).max() > 10 * x.std() for x in (voice, scratch)):
        return dict(
            method="clap",
            offset=(int(abs(voice).argmax()) - int(abs(scratch).argmax())) / RATE,
            drift_ppm=0,
            confidence=0.2,
            anchors=1,
        )
    return dict(method="unresolved", confidence=0, offset=None, drift_ppm=0, anchors=0)


def aligned(v):
    rate = 1 + v["drift_ppm"] / 1e6
    return (
        f"settb=AVTB,setpts=PTS*{rate:.12f}+({v['offset']:.9f})/TB,"
        "fps=60:start_time=0,tpad=stop_mode=clone:stop=-1"
    )


def sync(raw, config, folder):
    voice = signal(raw / config["voice"])
    tracks = []
    for item in config["videos"]:
        path = raw / item["file"]
        kinds = [s["codec_type"] for s in probe(path)["streams"]]
        if "video" not in kinds:
            raise ValueError("Missing video in " + path.name)
        if "offset" in item:
            result = dict(
                method="manual",
                confidence=None,
                drift_ppm=item.get("drift_ppm", 0),
                offset=item["offset"],
                anchors=0,
            )
        else:
            scratch = signal(path) if "audio" in kinds else np.array([])
            result = estimate(voice, scratch, config.get("clap"))
        print(path.name, result, flush=True)
        tracks.append(dict(file=path.name, role=item["role"], **result))
    atom(folder / "sync.json", dict(voice=config["voice"], videos=tracks))
    if any(v["offset"] is None for v in tracks):
        return
    first = next((v for v in tracks if v["role"] == "camera"), tracks[0])
    run(
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-i",
        raw / first["file"],
        "-i",
        raw / config["voice"],
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-vf",
        aligned(first) + ",fps=30,scale=960:-2,format=yuv420p",
        "-t",
        len(voice) / RATE,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-c:a",
        "aac",
        folder / "original.mp4",
    )
