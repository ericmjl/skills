# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Local render and join. Keep uncompressed audio until the last encode."""

import json
import math
import re
import subprocess
import wave
from array import array
from pathlib import Path

from timeline import FPS, SAMPLES, subtitles, timeline


def read(name):
    return json.loads(Path(name).read_text())


def save(name, obj):
    Path(name).write_text(json.dumps(obj, ensure_ascii=False, indent=2))


def run(*args, output=None):
    p = subprocess.run(
        list(map(str, args)),
        stdin=subprocess.DEVNULL,
        stdout=output or subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if p.returncode:
        raise RuntimeError(p.stderr.decode(errors="replace")[-2500:])
    return p.stderr.decode(errors="replace") if output else p.stdout.decode()


def probe(name, full=False):
    flags = ["-count_frames"] if full else []
    return json.loads(
        run(
            "ffprobe",
            "-v",
            "error",
            *flags,
            "-show_entries",
            "format=duration:stream=codec_type,width,height,avg_frame_rate,start_time,duration,nb_read_frames",
            "-of",
            "json",
            name,
        )
    )


def check(path, n):
    streams = probe(path, True)["streams"]
    v = next(x for x in streams if x["codec_type"] == "video")
    a = next(x for x in streams if x["codec_type"] == "audio")
    if int(v["nb_read_frames"]) != n or v["avg_frame_rate"] != "60/1":
        raise ValueError("Video frame count mismatch")
    for track in (v, a):
        if abs(float(track["duration"]) - n / FPS) > 0.005 or abs(float(track["start_time"])) > 0.005:
            raise ValueError("A/V duration or start offset out of tolerance")
    return streams


def source_audio():
    if Path("source.wav").exists():
        return
    run(
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-i",
        "source.mov",
        "-map",
        "0:a:0",
        "-af",
        "aresample=48000:async=1:first_pts=0",
        "-ac",
        "2",
        "-c:a",
        "pcm_s16le",
        "source.wav",
    )


def audio_edits(clips):
    source_audio()
    with wave.open("source.wav", "rb") as raw, open("cut.pcm", "wb") as out:
        for c in clips:
            first, count = c["f0"] * SAMPLES, (c["f1"] - c["f0"]) * SAMPLES
            raw.setpos(min(first, raw.getnframes()))
            audio = raw.readframes(count)
            if count - len(audio) // 4 > 4800:
                raise ValueError("Source audio ends too early")
            samples = array("h", audio.ljust(4 * count, b"\0"))
            fade = min(576, count // 4)
            for i in range(fade):
                gain = 0.5 - 0.5 * math.cos(math.pi * i / max(1, fade - 1))
                for idx in (2 * i, 2 * i + 1, -2 * i - 2, -2 * i - 1):
                    samples[idx] = round(gain * samples[idx])
            samples.tofile(out)


PCM = ["-f", "s16le", "-ar", "48000", "-ac", "2"]


def signal_outside(start, end):
    # Only inspect the uncovered portion, never change the normal gap threshold.
    with wave.open("source.wav", "rb") as source:
        first = round(start * 48000)
        if first >= source.getnframes():
            return False
        source.setpos(first)
        size = round(end * 48000) - first
        while size > 0:
            n = min(480, size)
            samples = array("h", source.readframes(n))
            if not samples:
                break
            if sum(v * v for v in samples) > len(samples) * (0.00075 * 32768) ** 2:
                return True
            size -= n
    return False


def length(path):
    info = probe(path)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), info["streams"][0])
    return round(float(v.get("duration", info["format"]["duration"])) * FPS)


def render(decisions, multi=None):
    frames = length("source.mov")
    source_audio()
    edl = timeline(
        read("vad.json"),
        read("transcript_b.json"),
        read("transcript_a.json"),
        decisions,
        frames,
        signal_outside,
    )
    save("edl.json", edl)
    if not edl["frames"]:
        return
    Path("clip.srt").write_text(subtitles([edl]))
    audio_edits(edl["clips"])
    expr = "+".join("between(n,%d,%d)" % (c["f0"], c["f1"] - 1) for c in edl["clips"])
    vf = "fps=fps=60:start_time=0,select='" + expr + "',settb=expr=1/60,setpts=N,"
    vf += "scale=1920:1080:force_original_aspect_ratio=decrease:force_divisible_by=2,"
    vf += "pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1"
    if multi:
        import layout

        raw, config = multi
        tracks = read("sync.json")["videos"]
        plan = layout.plan(raw, config, tracks, edl, decisions)
        save("layout.json", plan)
        args = layout.graph(raw, tracks, plan, edl, expr)
        audio_index = len(args) // 2
        filters = ["-/filter_complex", "views.txt", "-map", "[out]"]
        if config.get("denoise"):
            # Compensate the denoiser's 25 ms delay at 48 kHz, including its tail.
            count = edl["frames"] * SAMPLES
            filters += [
                "-af",
                "apad=pad_len=1200,afftdn=nr=6:nf=-45,atrim=start_sample=1200,"
                f"asetpts=N/SR/TB,apad=whole_len={count},atrim=end_sample={count}",
            ]
    else:
        Path("select.txt").write_text(vf)
        args = ["-i", "source.mov"]
        audio_index = 1
        filters = ["-map", "0:v:0", "-/filter:v", "select.txt"]
    run(
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        *args,
        *PCM,
        "-i",
        "cut.pcm",
        *filters,
        "-map",
        f"{audio_index}:a:0",
        "-fps_mode",
        "passthrough",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "17",
        "-bf",
        "0",
        "-g",
        "120",
        "-pix_fmt",
        "yuv420p",
        "-video_track_timescale",
        "15360",
        "-movie_timescale",
        "48000",
        "-c:a",
        "pcm_s16le",
        "clip.mov",
    )
    check("clip.mov", edl["frames"])


def sound_at_edge(x, y, side):
    # Require acoustic evidence immediately OUTSIDE the cut before extending it.
    source_audio()
    with wave.open("source.wav", "rb") as source:
        size = min((y - x) * SAMPLES, 1920)
        first = y * SAMPLES - size if side == "start" else x * SAMPLES
        if first >= source.getnframes():
            return False
        source.setpos(first)
        samples = array("h", source.readframes(size))
    step = 2 * 480
    for i in range(0, len(samples), step):
        block = samples[i : i + step]
        if block and sum(v * v for v in block) > len(block) * (0.0015 * 32768) ** 2:
            return True
    return False


def crossing(frame):
    # Recognition can guess a clipped English word from context.
    with wave.open("source.wav", "rb") as source:
        first = frame * SAMPLES - 480
        if first < 0 or first + 960 > source.getnframes():
            return False
        source.setpos(first)
        samples = array("h", source.readframes(960))
    return all(
        sum(v * v for v in block) > len(block) * (0.0035 * 32768) ** 2
        for block in (samples[:960], samples[960:])
    )


def audit(lang):
    from backend import transcribe
    from wordcheck import compare

    post = transcribe("clip.mov", lang, "")
    if not post:
        raise ValueError("Empty post-cut recognition. Inspect the rendered speech.")
    save("after.json", post)
    edl = read("edl.json")
    edl.setdefault(
        "removed",
        [[round(a * FPS), round(b * FPS)] for a, b in read("decisions.json").get("remove", [])],
    )
    return compare(
        edl,
        read("transcript_b.json"),
        read("transcript_a.json"),
        read("after.json"),
        crossing if Path("source.wav").exists() else None,
    )


def checked_render(lang, multi=None):
    from wordcheck import enlarge, improved

    decision = read("decisions.json")
    render(decision, multi)
    initial = audit(lang)
    spans = enlarge(initial, read("edl.json"), decision, sound_at_edge)
    chosen = initial
    if spans and not decision.get("layouts"):
        files = ["clip.mov", "clip.srt", "edl.json"] + (["layout.json"] if multi else [])
        for name in files:
            Path(name).replace("first-" + name)
        render(dict(decision, protect=decision.get("protect", []) + spans), multi)
        candidate = audit(lang)
        if improved(initial, candidate, spans):
            chosen = candidate
        else:
            for name in files:
                Path("first-" + name).replace(name)
        chosen["retry"] = dict(
            extended=spans,
            accepted=chosen is candidate,
            before=initial["issues"],
            after=candidate["issues"],
        )
    save("word_check.json", chosen)


def measure(src, raw=False):
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-nostats",
        "-hide_banner",
        *(PCM if raw else []),
        "-i",
        src,
        "-vn",
        "-af",
        "loudnorm=I=-14:LRA=11:TP=-1.7:print_format=json",
        "-f",
        "null",
        "-",
    ]
    data = run(*cmd, output=subprocess.DEVNULL)
    return json.loads(re.findall(r"\{[^{}]*input_i[^{}]*\}", data)[-1])


def join(count):
    n = 0
    parts = []
    with open("video.h264", "wb") as v, open("mix.pcm", "wb") as a:
        for i in range(count):
            edl = read(f"{i}.json")
            path = f"{i}.mov"
            parts.append(edl)
            run(
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-i",
                path,
                "-map",
                "0:v:0",
                "-c:v",
                "copy",
                "-bsf:v",
                "h264_mp4toannexb",
                "-f",
                "h264",
                "-",
                output=v,
            )
            run(
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-i",
                path,
                "-map",
                "0:a:0",
                *PCM,
                "-",
                output=a,
            )
            n += edl["frames"]
            if a.tell() != n * SAMPLES * 4:
                raise ValueError("Unexpected PCM length at part " + str(i))
            Path(path).unlink()
    srt = subtitles(parts)
    Path("final.srt").write_text(srt)
    m = measure("mix.pcm", True)
    limit = -1.7
    gain = 0.0
    for i in range(4):
        af = (
            f"loudnorm=I=-14:LRA=11:TP={limit:.3f}:measured_I={m['input_i']}:"
            f"measured_LRA={m['input_lra']}:measured_TP={m['input_tp']}:"
            f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true,"
            f"aresample=48000,volume={gain:.3f}dB,apad=whole_len={n * SAMPLES},"
            f"atrim=end_sample={n * SAMPLES},asetpts=N/SR/TB"
        )
        run(
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-nostdin",
            "-fflags",
            "+genpts",
            "-r",
            "60",
            "-f",
            "h264",
            "-i",
            "video.h264",
            *PCM,
            "-i",
            "mix.pcm",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-af",
            af,
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "aac",
            "-b:a",
            "256k",
            "-movie_timescale",
            "48000",
            "-movflags",
            "+faststart",
            "final.mp4",
        )
        after = measure("final.mp4")
        diff = float(after["input_i"]) + 14
        peak = float(after["input_tp"])
        if abs(diff) <= 0.1 and peak <= -1.5:
            break
        gain -= diff
        if peak > -1.5:
            limit -= peak + 1.72
    if not (abs(diff) <= 0.2 and peak <= -1.5):
        raise ValueError("Final loudness or true peak out of range")
    streams = check("final.mp4", n)
    save(
        "report.json",
        dict(
            frames=n,
            duration=n / FPS,
            streams=streams,
            loudness=after,
            cues=srt.count(" --> "),
            parts=len(parts),
        ),
    )
