"""Final MP4 checks. Media commands run only in the current DGX job."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tarfile

FPS = 60
VIDEO = "output.mp4"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as src:
        for block in iter(lambda: src.read(2**20), b""):
            h.update(block)
    return h.hexdigest()


def run(*args):
    result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stderr[-2000:])
    return result


def packets(rows):
    # Presentation order can differ from the H.264 decode order.
    pts = sorted((int(p["pts"]), int(p["duration"])) for p in rows)
    require(pts and all(d > 0 for _, d in pts), "Missing packets or invalid packet duration")
    for (p, d), (next_pts, _) in zip(pts, pts[1:]):
        require(p+d == next_pts, f"Packet gap or overlap at PTS {p} to {next_pts}")
    return dict(count=len(pts), first=list(pts[0]), last=list(pts[-1]),
                lengths=sorted({d for _, d in pts}))


def check_decode(report, frames):
    streams = report["streams"]
    require(len(streams) == 2 and {s["codec_type"] for s in streams} == {"video", "audio"},
            "Expected one video and one audio stream")
    require(report["decoded"] == frames > 0, "Incomplete final decode")
    for s in streams:
        kind = s["codec_type"]
        data = report[kind]
        num, den = map(int, s["time_base"].split("/"))
        tick = num / den
        start, first_duration = data["first"]
        require(tick > 0 and int(s["nb_frames"]) == data["count"] > 0,
                f"Unexpected {kind} packet count")
        require(abs(float(s["start_time"])) <= .001 and
                abs(float(s["duration"])-frames/FPS) <= .001 and
                abs(sum(data["last"])*tick-frames/FPS) <= .001,
                f"Unexpected {kind} presentation range")
        if kind == "video":
            require(start == 0 and data["count"] == frames and
                    len(data["lengths"]) == 1 and first_duration * num * FPS == den,
                    "Video must start at zero and advance at 60 fps")
        else:
            # AAC priming can occupy a packet preceding the first presented sample.
            require(start <= 0 <= start+first_duration, "Unexpected audio priming")


def intervals(log, label, duration):
    values = re.findall(label+r"_(start|end):\s*([^\s|]+)", log)
    require(len(values) % 2 == 0, "Incomplete " + label + " detection")
    spans = []
    for (left, start), (right, end) in zip(values[::2], values[1::2]):
        a, b = float(start), float(end)
        require(left == "start" and right == "end" and 0 <= a <= b <= duration+.05,
                "Invalid interval for " + label)
        spans.append([a, min(b, duration)])
    return spans


def probe(frames):
    def inspect(*args):
        return json.loads(run("ffprobe", "-v", "error", *args, "-of", "json", VIDEO).stdout)
    info = inspect("-show_entries", "stream=codec_type,time_base,nb_frames,duration,start_time")
    for kind, selector in (("video", "v:0"), ("audio", "a:0")):
        raw = inspect("-select_streams", selector, "-show_packets", "-show_entries", "packet=pts,duration")
        info[kind] = packets(raw["packets"])
        del raw
    result = run("ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-xerror",
                 "-progress", "pipe:1", "-i", VIDEO, "-map", "0:v:0", "-map", "0:a:0",
                 "-vf", "scale=160:90:flags=fast_bilinear,blackdetect=d=0.20:pic_th=0.98:pix_th=0.08",
                 "-af", "silencedetect=n=-48dB:d=0.80", "-f", "null", "-")
    stats = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    require(stats.get("progress") == "end", "Decoder did not finish")
    info.update(decoded=int(stats["frame"]), mp4=file_hash(VIDEO),
                black=intervals(result.stderr, "black", frames/FPS),
                silence=intervals(result.stderr, "silence", frames/FPS))
    check_decode(info, frames)
    return info


def schedule(frames, windows, report):
    # Include every detected interval, even if a planned clip already overlaps it.
    items = [dict(window) for window in windows]
    for kind in ("black", "silence"):
        for start, end in report[kind]:
            a = max(0, math.floor((start-1.5)*FPS))
            stop = min(frames, math.ceil((end+1.5)*FPS))
            while a < stop:
                b = min(stop, a+12*FPS)
                items.append(dict(first=a, stop=b, reason=kind, interval=[start, end]))
                if b == stop:
                    break
                a = b-FPS
    require(items and all(0 <= w["first"] < w["stop"] <= frames and
                          w["stop"]-w["first"] <= 24*FPS for w in items), "Invalid final samples")
    return {f"clip-{i:04d}": item for i,item in enumerate(items, 1)}


def capture(items):
    with tarfile.open("final-clips.tar", "w") as archive:
        for key, item in items.items():
            count = item["stop"]-item["first"]
            seconds = count/FPS
            args = ("ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-xerror", "-y",
                    "-ss", f"{item['first']/FPS:.8f}", "-i", VIDEO)
            audio, image = Path(key+".wav"), Path(key+".jpg")
            run(*args, "-t", f"{seconds:.8f}", "-map", "0:a:0", "-ac", "1", "-ar", "16000",
                "-c:a", "pcm_s16le", str(audio))
            require(abs(audio.stat().st_size/32000-seconds) < .06, "Short final audio clip")
            filt = f"fps={12*FPS}/{count},scale=600:338:flags=lanczos,tile=3x4:padding=2"
            run(*args, "-an", "-vf", filt, "-frames:v", "1", "-q:v", "2", "-update", "1", str(image))
            for path in (audio, image):
                require(path.stat().st_size > 0, "Empty final evidence")
                archive.add(path, arcname=path.name)
                path.unlink()


def main():
    root = Path.cwd()
    require(root.parent == Path("/dev/shm") and re.fullmatch("dub-[0-9a-f]{32}", root.name),
            "Private DGX job required")
    os.umask(0o077)
    os.environ.update(HOME=str(root), TMPDIR=str(root), CUDA_CACHE_DISABLE="1")
    request = json.loads(Path("final-request.json").read_text())
    frames = request["frames"]
    report = probe(frames)
    capture(schedule(frames, request["windows"], report))
    Path("final-decode.json").write_text(json.dumps(report))


if __name__ == "__main__":
    main()
