# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Render synchronized narration locally."""

import json
import math
import re
import subprocess
import wave
from pathlib import Path

FPS = 60


def run(*args, output=None, stderr=False):
    p = subprocess.run(
        list(map(str, args)),
        stdin=subprocess.DEVNULL,
        stdout=output if output is not None else subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if p.returncode:
        raise RuntimeError(p.stderr.decode(errors="replace")[-3000:])
    return (p.stderr if stderr else p.stdout or b"").decode(errors="replace")


def ff(*args, **kw):
    return run("ffmpeg", "-nostdin", "-v", "error", "-xerror", "-y", *args, **kw)


def measure(src):
    log = run(
        "ffmpeg",
        "-nostdin",
        "-nostats",
        "-hide_banner",
        "-i",
        src,
        "-map",
        "0:a:0",
        "-af",
        "loudnorm=I=-14:LRA=11:TP=-1.8:print_format=json",
        "-f",
        "null",
        "-",
        stderr=True,
    )
    obj = json.loads(re.findall(r"\{[^{}]*input_i[^{}]*\}", log)[-1])
    if not all(math.isfinite(float(obj[key])) for key in ("input_i", "input_tp")):
        raise ValueError("Invalid loudness reading")
    return obj


def inspect(path, count=False):
    return json.loads(
        run(
            "ffprobe",
            "-v",
            "error",
            *(["-count_frames"] if count else []),
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            path,
        )
    )


def track(info, kind):
    return next(s for s in info["streams"] if s["codec_type"] == kind)


def picture_clock(u, start, end):
    n = u["frames"]
    knots = u.get("knots", [[start, 0], [end, n]])
    if (
        abs(knots[0][0] - start) > 0.0001
        or abs(knots[-1][0] - end) > 0.025
        or knots[0][1] != 0
        or knots[-1][1] != n
        or len(knots) < 2
    ):
        raise ValueError("Invalid screen boundaries")
    rates = []
    for (a, x), (b, y) in zip(knots, knots[1:]):
        if (
            not all(math.isfinite(t) for t in (a, b, x, y))
            or not b - a >= 1 / FPS
            or y <= x
            or not isinstance(y, int)
            or not isinstance(x, int)
        ):
            raise ValueError("Non-monotonic screen timeline")
        rates.append((y - x) / FPS / (b - a))
    expr = f"(PTS-STARTPTS)*{rates[0]:.12f}"
    for i, (at, _) in enumerate(knots[1:-1], 1):
        expr += f"+({rates[i] - rates[i - 1]:.12f})*max(0,PTS-STARTPTS-{at - start:.9f}/TB)"
    return expr


def assemble(units, stop):
    total = 0
    codec = ["libx264", "-threads", "4", "-preset", "veryfast", "-crf", "17"]
    with wave.open("mono.wav", "wb") as mix, open("picture.h264", "wb") as out:
        mix.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        for index, u in enumerate(units):
            start = u["start"]
            end = units[index + 1]["start"] if index + 1 < len(units) else stop
            n = u["frames"]
            with wave.open(u["id"] + ".wav", "rb") as src:
                if (src.getnchannels(), src.getsampwidth(), src.getframerate()) != (1, 2, 24000):
                    raise ValueError("Invalid take format")
                samples = src.getnframes()
                hold = u.get("hold_frames", 0)
                if (
                    type(hold) is not int
                    or not 0 <= hold <= 360
                    or samples != u["samples"]
                    or not 0 <= (n - hold) * 400 - samples < 400
                ):
                    raise ValueError("Unexpected take duration")
                mix.writeframes(src.readframes(samples) + bytes(2 * (n * 400 - samples)))
            if end - start < 1 / FPS:
                raise ValueError("Invalid source range")
            expr = picture_clock(u, start, end)
            vf = (
                f"settb=AVTB,setpts='{expr}',fps=60,"
                f"tpad=stop_mode=clone:stop_duration=0.2,trim=end_frame={n},setpts=N/(60*TB),"
                "scale=1920:1080:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                "pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1"
            )
            ff(
                "-ss",
                start,
                "-t",
                end - start,
                "-i",
                "source.mp4",
                "-map",
                "0:v:0",
                "-an",
                "-vf",
                vf,
                "-fps_mode",
                "passthrough",
                "-c:v",
                *codec,
                "-bf",
                0,
                "-g",
                120,
                "-pix_fmt",
                "yuv420p",
                "-f",
                "h264",
                "-",
                output=out,
            )
            total += n
            Path("progress.txt").write_text(f"{index + 1}/{len(units)} {total}")
    return total


def normalize(filters, write=False):
    args = ["-ar", 48000, "-ac", 2, "-c:a", "pcm_s24le", "master.wav"] if write else ["-f", "null", "-"]
    log = run(
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-nostats",
        "-xerror",
        "-y",
        "-i",
        "mono.wav",
        "-map",
        "0:a:0",
        "-af",
        filters,
        *args,
        stderr=True,
    )
    result = json.loads(re.findall(r"\{[^{}]*input_i[^{}]*\}", log)[-1])
    fields = (
        ("output_i", "output_tp")
        if write
        else ("input_i", "input_lra", "input_tp", "input_thresh", "target_offset")
    )
    if not all(math.isfinite(float(result[key])) for key in fields):
        raise ValueError("Invalid loudness pass measurement")
    return result


def finish(plan):
    receipt = json.loads(Path("assembly.json").read_text())
    frames, duration = receipt["frames"], receipt["source_duration"]
    if receipt["key"] != plan["key"] or frames != sum(u["frames"] for u in plan["units"]):
        raise ValueError("Assembly does not match the reviewed timeline")
    base = "pan=stereo|c0=c0|c1=c0,loudnorm=I=-14:LRA=11:TP=-3.5:print_format=json"
    first = normalize(base)
    length = (
        f"aresample=48000,apad=whole_len={frames * 800},atrim=end_sample={frames * 800},asetpts=N/SR/TB"
    )
    params = (
        f":measured_I={first['input_i']}:measured_LRA={first['input_lra']}:measured_TP={first['input_tp']}"
        f":measured_thresh={first['input_thresh']}:offset={first['target_offset']}:linear=false"
    )
    second = normalize(base + params + "," + length, True)
    gain = -14.0 - float(second["output_i"])
    history = []
    ceiling = -3.5
    for attempt in range(3):
        af = f"volume={gain:.4f}dB"
        if attempt or gain + float(second["output_tp"]) > -2.7:
            af += (
                f",aresample=192000,alimiter=limit={10 ** (ceiling / 20):.6f}:attack=5:release=80:"
                "level=false:latency=true," + length
            )
        ff(
            "-fflags",
            "+genpts",
            "-r",
            60,
            "-f",
            "h264",
            "-i",
            "picture.h264",
            "-i",
            "master.wav",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-af",
            af,
            "-ar",
            48000,
            "-ac",
            2,
            "-c:a",
            "aac",
            "-b:a",
            "256k",
            "-movie_timescale",
            48000,
            "-movflags",
            "+faststart",
            "output.mp4",
        )
        measured = measure("output.mp4")
        history.append(measured)
        delta = -14.0 - float(measured["input_i"])
        peak = float(measured["input_tp"])
        if abs(delta) <= 0.2 and peak <= -1.5:
            break
        gain += delta
        if peak > -1.5:
            ceiling -= max(0.5, peak + 1.9)
    else:
        raise ValueError("Encoded audio out of range: " + str(history))
    if plan["stop"] is not None:
        ff("-i", "master.wav", "-af", af, "-ar", 48000, "-ac", 2, "-c:a", "pcm_s16le", "stereo.wav")
    info = inspect("output.mp4", True)
    video, audio = track(info, "video"), track(info, "audio")
    if (
        int(video["nb_read_frames"]) != frames
        or video["avg_frame_rate"] != "60/1"
        or (video["width"], video["height"]) != (1920, 1080)
    ):
        raise ValueError("Frame count mismatch")
    if (video["codec_name"], audio["codec_name"], int(audio["sample_rate"]), audio["channels"]) != (
        "h264",
        "aac",
        48000,
        2,
    ):
        raise ValueError("Unexpected output encoding")
    for stream in (video, audio):
        if (
            abs(float(stream["duration"]) - frames / FPS) > 0.025
            or abs(float(stream["start_time"])) > 0.01
        ):
            raise ValueError("A/V duration or start mismatch")
    report = dict(
        frames=frames,
        duration=frames / FPS,
        source_duration=duration,
        loudness=measured,
        first_pass=first,
        second_pass=second,
        encoded_checks=history,
        streams=info["streams"],
    )
    Path("report.json").write_text(json.dumps(report, indent=2))
