# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy","pypdf","opencc-python-reimplemented"]
# ///
"""Build a local simultaneous recording and exercise delivery in a new folder."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import backend
import multitrack
import talk
from backend import atom, read


def ff(*args):
    return subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", *map(str, args)])


def utterance(a, b, text):
    return dict(start=a, end=b, text=text, words=[dict(start=a, end=b, word=text)])


def recognize(path, *args):
    if str(path) == "clip.mov":
        return [
            utterance(0.3, 2.5, "Welcome."),
            utterance(3.3, 5.7, "Here is the example."),
            utterance(6.3, 8.7, "Compare both views."),
            utterance(9.3, 11.7, "Thank you."),
        ]
    assert path.name == "mic.wav"
    return [
        utterance(0.3, 2.5, "Welcome."),
        utterance(3, 4, "Show the screen here."),
        utterance(4.3, 6.7, "Here is the example."),
        utterance(7.3, 9.7, "Compare both views."),
        utterance(10.3, 12.7, "Thank you."),
    ]


def main(root):
    assert talk.directives.guess("Use the camera.") == ("content", "none")
    voice = np.random.default_rng(0).normal(size=241 * 2000)
    long = multitrack.estimate(voice, np.roll(voice, 422))
    assert abs(long["offset"] + 0.211) < 0.001
    times = np.arange(len(voice))
    drifted = np.interp(times * 1.00015 - 422, times, voice)
    long = multitrack.estimate(voice, drifted)
    print("241 seconds, true -0.211 s, 150 ppm", long)
    assert abs(long["offset"] + 0.211) < 0.002 and abs(long["drift_ppm"] - 150) < 10
    assert multitrack.estimate(voice, np.zeros(4000))["method"] == "unresolved"
    spike = np.zeros(16000)
    spike[3000] = 1
    assert multitrack.estimate(spike, np.roll(spike, 500), True)["offset"] == -0.25
    raw = root / "raw"
    raw.mkdir(parents=True)
    mic = raw / "mic.wav"
    ff(
        "-f",
        "lavfi",
        "-i",
        "anoisesrc=d=13:r=48000:a=0.12:seed=42",
        "-af",
        "aeval='val(0)+0.1*sin(2*PI*300*t)+0.65*between(t,1,1.003)'",
        mic,
    )
    truth = {"headshot.mov": (-0.4, 500, "red"), "screen.mov": (0.2, -500, "blue")}
    for name, (offset, ppm, color) in truth.items():
        rate = 1 + ppm / 1e6
        shift = "adelay=400:all=1" if offset < 0 else "atrim=start=0.2,asetpts=PTS-STARTPTS"
        # The same white flash occurs on both recordings at voice time 8.2.
        # A simple portrait and a slide make it easy to inspect the switch in the browser.
        if color == "red":
            design = (
                "drawbox=x=92:y=125:w=136:h=64:color=0x852737:t=fill,"
                "drawbox=x=144:y=99:w=32:h=38:color=0xf69c72:t=fill,"
                "drawbox=x=119:y=24:w=82:h=87:color=0xffbf93:t=fill,"
                "drawbox=x=114:y=17:w=92:h=27:color=0x482233:t=fill,"
                "drawbox=x=134:y=58:w=9:h=9:color=0x482233:t=fill,"
                "drawbox=x=177:y=58:w=9:h=9:color=0x482233:t=fill,"
                "drawbox=x=148:y=87:w=24:h=3:color=0x852737:t=fill,"
            )
        else:
            design = (
                "drawbox=x=24:y=20:w=96:h=6:color=0x89dcff:t=fill,"
                "drawbox=x=24:y=33:w=52:h=4:color=0x89dcff:t=fill,"
                "drawbox=x=24:y=156:w=272:h=2:color=0x89dcff:t=fill,"
                + "".join(
                    f"drawbox=x={34 + 44 * i}:y={156 - h}:w=30:h={h}:color=0x58d6ff:t=fill,"
                    for i, h in enumerate([30, 46, 37, 70, 95, 116])
                )
            )
        vf = (
            design
            + f"drawbox=color=white:t=fill:enable='between(t,{(8.2 - offset) / rate},{(8.6 - offset) / rate})'"
        )
        ff(
            "-f",
            "lavfi",
            "-i",
            f"color={'0xe94e49' if color == 'red' else '0x2347ec'}:s=320x180:r=60:d=14",
            "-i",
            mic,
            "-vf",
            vf,
            "-af",
            f"{shift},asetrate={round(48000 * rate)},aresample=48000,volume=0.3",
            "-c:v",
            "libx264",
            "-c:a",
            "pcm_s16le",
            raw / name,
        )
    session = talk.Session(root)
    assert session.sources() == [mic]
    config = dict(session.tracks(), clap=True, denoise=True, crossfade=0.15, minimum=2)
    atom(root / "multitrack.json", config)
    session.data.mkdir(parents=True)
    with (
        patch.dict(os.environ, VIDEO_EDIT_LLM_PROVIDER=""),
        patch.object(backend, "transcribe", recognize),
        patch.object(talk, "active", return_value=False),
    ):
        session.next(0, 0, "", "auto", None, False)
        d = session.paths(mic)[0]
        for v in read(d / "sync.json")["videos"]:
            offset, ppm, color = truth[v["file"]]
            print("True", offset, ppm, "measured", v)
            assert abs(v["offset"] - offset) < 0.004 and abs(v["drift_ppm"] - ppm) < 100
        decision = read(d / "decisions.json")
        assert decision["remove"] == [[3, 4]]
        atom(d / "decisions.json", dict(decision, reviewed=True))
        session.render(mic)
        edl = read(d / "edl.json")
        assert edl["frames"] == 720 and edl["clips"][1] == dict(f0=240, f1=780, dst=180)
        plan = read(d / "layout.json")
        assert [s["layout"] for s in plan["shots"]] == ["camera", "screen", "side-by-side", "camera"], (
            plan
        )
        manifest = session.manifest()
        session.prejoin(manifest, session.prejoin(manifest))
        session.join()
        session.localize()
        folder, report, rows = session.assembly()
        assert len(rows) == 4
        translations = read(folder / "translations.json")
        for c, zh, hant in zip(
            translations["cues"],
            ["欢迎。", "这个例子。", "对比两边。", "谢谢。"],
            ["歡迎。", "這個例子。", "對比兩邊。", "謝謝。"],
            strict=True,
        ):
            c.update(zh=zh, hant=hant)
        atom(folder / "translations.json", dict(translations, reviewed=True))
        session.deliver("20261225")
        video = root / "final/20261225.mp4"
        # Compare decoded voice with the corresponding original after the one-second cut.
        before = np.frombuffer(backend.audio(mic), "<i2").astype(float)
        after = np.frombuffer(backend.audio(video), "<i2").astype(float)
        for second, source in [(1, 1), (7, 8)]:
            start = second * 16000
            pos, score = multitrack.match(
                after[start - 800 : start + 8800], before[source * 16000 : source * 16000 + 8000]
            )
            assert abs(pos - 800) <= 2 and score > 0.2, (pos, score)
        frames = np.frombuffer(
            ff("-i", video, "-vf", "scale=16:8", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"), np.uint8
        ).reshape(-1, 8, 16, 3)
        assert len(frames) == 720 and frames[60, 4, 2, 0] > 200 and frames[240, 4, 4, 2] > 200
        assert all(50 < value < 200 for value in frames[184, 4, 2, [0, 2]])
        assert frames[400, 4, 1, 0] > 200 and frames[400, 4, 12, 2] > 200
        for col in (3, 12):
            flashes = np.where(frames[:, 4, col].min(axis=1) > 200)[0]
            assert abs(int(flashes[0]) - 432) <= 2 and abs(int(flashes[-1]) - 455) <= 2, flashes
        html = video.with_suffix(".html").read_text()
        markers = json.loads(html.split('id="data">')[1].split("</script>")[0])["markers"]
        choices = [dict(id=m["id"], status="approved", note="") for m in markers]
        assert sum(m["type"] == "layout" for m in markers) == 4
        choices[0]["layout"] = "pip"
        export = root / "export.json"
        atom(export, dict(revision=html.split('revision="')[1].split('"')[0], decisions=choices))
        session.apply_review(export)
        saved = read(folder / "review_decisions.json")["decisions"][0]
        assert saved["layout"] == "pip" and saved["marker"]["frame"] == 0
        session.use_layouts()
        session.render(mic)
        assert read(d / "layout.json")["shots"][0]["layout"] == "pip"
        assert read(d / "edl.json")["clips"] == plan["clips"]
        picture = np.frombuffer(
            ff(
                "-ss",
                "1",
                "-i",
                session.paths(mic)[1],
                "-frames:v",
                1,
                "-vf",
                "scale=16:8",
                "-pix_fmt",
                "rgb24",
                "-f",
                "rawvideo",
                "-",
            ),
            np.uint8,
        ).reshape(8, 16, 3)
        assert picture[1, 1, 2] > 200 and picture[6, 14, 0] > 150
        print("Passed", video, report["loudness"]["input_i"], "LUFS")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    main(cli.parse_args().folder.resolve())
