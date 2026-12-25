# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow"]
# ///
"""Measure changes in screen recordings. No model or network."""

import json
import math
import subprocess
from collections import deque
from pathlib import Path

RATE = 5
WIDTH, HEIGHT = 640, 360
MASK = lambda threshold: [0 if i < threshold else 255 for i in range(256)]


def frames(path, first, stop):
    from PIL import Image

    args = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-threads",
        "6",
        "-ss",
        str(first),
        "-i",
        path,
        "-an",
    ]
    if stop is not None:
        args += ["-t", str(stop - first)]
    args += [
        "-vf",
        f"fps={RATE}:round=near,scale={WIDTH}:{HEIGHT}:flags=bilinear",
        "-pix_fmt",
        "rgb24",
        "-f",
        "rawvideo",
        "-",
    ]
    size = WIDTH * HEIGHT * 3
    with subprocess.Popen(args, stdout=subprocess.PIPE) as proc:
        while True:
            raw = proc.stdout.read(size)
            if not raw:
                break
            if len(raw) != size:
                raise ValueError("Incomplete scan frame")
            yield Image.frombytes("RGB", (WIDTH, HEIGHT), raw)
        if proc.wait():
            raise ValueError("Screen decode failed")


def scan(path, first, stop, sheet=False):
    from PIL import Image, ImageDraw
    from PIL import ImageChops as ch

    duration = float(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=duration",
                "-of",
                "csv=p=0",
                path,
            ]
        )
    )
    stop = min(stop, duration) if stop is not None else duration
    if not 0 <= first < stop:
        raise ValueError("Invalid scan range")
    prev = None
    pending = deque()
    rows, thumbs = [], []
    visible = MASK(36)
    colorful = MASK(42)

    def count(mask):
        return mask.histogram()[255]

    def persist(row, past, added, future):
        if row[1] > 8500:
            return
        remaining = ch.subtract(future, past)
        stable = ch.darker(added, remaining)
        row[3] = count(stable)
        if row[3] >= 4:
            row[4:] = list(stable.getbbox())

    for n, image in enumerate(frames(path, first, stop)):
        time = round(first + (n + 0.5) / RATE, 4)
        if sheet and n % (RATE * 30) == 0:
            thumb = image.resize((320, 180))
            ImageDraw.Draw(thumb).text(
                (2, 2), str(int(time)), fill="white", stroke_width=2, stroke_fill="black"
            )
            thumbs.append(thumb)
        r, g, b = image.split()
        sat = ch.subtract(ch.lighter(ch.lighter(r, b), g), ch.darker(ch.darker(r, b), g))
        ink = sat.point(colorful)
        gray = image.convert("L")
        if prev is not None:
            old, color = prev
            diff = ch.difference(old, gray).point(visible)
            added = ch.subtract(ink, color)
            changed = count(diff)
            row = [
                time,
                changed,
                count(added) - count(ch.subtract(color, ink)),
                0,
                *(diff.getbbox() or (0, 0, 0, 0)),
            ]
            rows.append(row)
            pending.append((row, color, added))
            if len(pending) > 3:
                persist(*pending.popleft(), ink)
        prev = gray, ink
    if prev is None or abs((len(rows) + 1) / RATE - (stop - first)) > 0.35:
        raise ValueError("Screen scan incomplete")
    while pending:
        persist(*pending.popleft(), prev[1])
    if thumbs:
        contact = Image.new("RGB", (320 * 5, 180 * math.ceil(len(thumbs) / 5)))
        for j, thumb in enumerate(thumbs):
            contact.paste(thumb, (320 * (j % 5), 180 * (j // 5)))
        contact.save("overview.jpg", quality=88)
    return dict(
        version=1,
        rate=RATE,
        first=first,
        stop=stop,
        duration=duration,
        columns="time delta chroma_delta persistent x0 y0 x1 y1",
        rows=rows,
    )


def stills(path, points):
    from PIL import Image, ImageDraw

    if len(points) > 120:
        raise ValueError("Too many frames for one sheet")
    sheet = Image.new("RGB", (1280, 380 * math.ceil(len(points) / 2)))
    for i, point in enumerate(points):
        if not isinstance(point, (int, float)) or not 0 <= point < 86400:
            raise ValueError("Bad frame time")
        raw = subprocess.check_output(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-ss",
                str(point),
                "-i",
                path,
                "-an",
                "-frames:v",
                "1",
                "-vf",
                "scale=640:360:flags=lanczos",
                "-pix_fmt",
                "rgb24",
                "-f",
                "rawvideo",
                "-",
            ]
        )
        im = Image.frombytes("RGB", (640, 360), raw)
        x, y = i % 2 * 640, i // 2 * 380
        sheet.paste(im, (x, y))
        ImageDraw.Draw(sheet).text((x + 4, y + 360), f"{point:.2f} s", fill="white")
    sheet.save("stills.jpg", quality=94)


def audio_check():
    # Compare 10 ms energy envelopes. Loudness normalization changes gain, so test lag, not equality.
    import array

    def envelope(path):
        raw = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-i",
                path,
                "-map",
                "0:a:0",
                "-vn",
                "-ac",
                "1",
                "-ar",
                "8000",
                "-f",
                "s16le",
                "-",
            ]
        )
        samples = array.array("h", raw)
        return [
            math.log1p(sum(x * x for x in samples[n : n + 80]) / 80)
            for n in range(0, len(samples) - 79, 80)
        ]

    ref, heard = envelope("mono.wav"), envelope("output.mp4")

    def score(a, b):
        ma, mb = sum(a) / len(a), sum(b) / len(b)
        va, vb = sum((v - ma) ** 2 for v in a), sum((v - mb) ** 2 for v in b)
        return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / max(0.00001, math.sqrt(va * vb))

    start = 0
    out = []
    for unit in json.loads(Path("request.json").read_text())["units"]:
        a = round(start * 100 / 60) + 20
        start += unit["frames"]
        b = round(start * 100 / 60) - 20
        if b - a < 20:
            a, b = max(2, a - 18), b + 18
        if b <= a:
            raise ValueError("Audio unit too short to validate")
        lim = min(14, a, len(heard) - b)
        if lim < 0:
            raise ValueError("Decoded output too short")
        same = score(ref[a:b], heard[a:b])
        corr, lag = (
            (same, 0)
            if same >= 0.965
            else max((score(ref[a:b], heard[a + k : b + k]), k) for k in range(-lim, lim + 1))
        )
        out.append(dict(id=unit["id"], score=round(corr, 4), lag_ms=lag * 10))
    failed = [r["id"] for r in out if abs(r["lag_ms"]) > 40 or r["score"] < 0.70]
    return dict(failed=failed, units=out)


def activity(path):
    """Fraction of changed pixels per half-second, using small grayscale frames."""
    args = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-i",
        path,
        "-an",
        "-vf",
        "fps=2:start_time=0,scale=96:54",
        "-pix_fmt",
        "gray",
        "-f",
        "rawvideo",
        "-",
    ]
    scores = []
    previous = None
    with subprocess.Popen(args, stdout=subprocess.PIPE) as proc:
        while frame := proc.stdout.read(96 * 54):
            scores.append(sum(abs(a - b) > 24 for a, b in zip(frame, previous or frame)) / len(frame))
            previous = frame
        if proc.wait():
            raise ValueError("Cannot measure screen activity")
    return scores
