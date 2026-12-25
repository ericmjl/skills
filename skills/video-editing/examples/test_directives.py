# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy","pypdf","opencc-python-reimplemented"]
# ///
"""Run with uv run and a fresh output directory."""

import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "scripts"))
import backend
import talk
from backend import atom, read
from directives import guess

root = Path(sys.argv[1]).resolve()
raw = root / "raw"
raw.mkdir(parents=True)
src = raw / "lesson.mp4"
subprocess.run(
    [
        "ffmpeg",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        "testsrc=size=640x360:rate=30",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440",
        "-t",
        "8",
        "-pix_fmt",
        "yuv420p",
        str(src),
    ],
    check=True,
)
atom(raw / "lesson.mp4.edits.json", [dict(time=5.4, edit="Title: Results")])
assert talk.directives.events_for(src) == [dict(time=5.4, edit="Title: Results")]
(raw / "lesson.mp4.edits.json").unlink()
(raw / "lesson.mp4.edits.md").write_text(
    "- [00:05.4] Title: Results\n- 5.6s: Edit sentence\n- [00:00:05.8] Done\n- 6.1: Next"
)
assert [r["time"] for r in talk.directives.events_for(src)] == [5.4, 5.6, 5.8, 6.1]
rows = read(here / "transcript.json")


def fake(path, *args):
    result = rows
    if str(path) == "clip.mov":
        result = [
            dict(start=0.3, end=2, text=rows[2]["text"]),
            dict(start=2.8, end=4.4, text=rows[-1]["text"]),
        ]
    return [dict(r, words=[dict(start=r["start"], end=r["end"], word=r["text"])]) for r in result]


session = talk.Session(root)
session.data.mkdir(parents=True)
with (
    patch.dict(os.environ, VIDEO_EDIT_LLM_PROVIDER=""),
    patch.object(backend, "transcribe", fake),
    patch.object(talk, "active", return_value=False),
):
    session.next(0, 0, "", "auto", None, False)
    d = session.paths(src)[0]
    data = read(d / "directives.json")
    assert [x["applied"] for x in data["directives"]] == [True, True, False]
    assert data["directives"][-1]["log"][0]["time"] == 5.4
    assert guess("重来")[0] == "retake"
    assert guess("Do not cut that.") == ("content", "none")
    assert guess("语音助手，修改字幕。") == ("command", "subtitle")
    assert guess("Move this section before the introduction.") == ("meta", "reorder")
    decision = read(d / "decisions.json")
    atom(d / "decisions.json", dict(decision, reviewed=True))
    session.render(src)
    assert read(d / "edl.json")["frames"] == 264
    manifest = session.manifest()
    session.prejoin(manifest, session.prejoin(manifest))
    session.join()
    session.localize()
    folder, report, captions = session.assembly()
    translations = read(folder / "translations.json")
    for c in translations["cues"]:
        c.update(
            zh=["正确答案。", "下一个例子。"][c["id"] - 1],
            hant=["正確答案。", "下一個例子。"][c["id"] - 1],
        )
    atom(folder / "translations.json", dict(translations, reviewed=True))
    session.deliver("20261225")
    html = (root / "final/20261225.html").read_text()
    payload = json.loads(html.split('id="data">')[1].split("</script>")[0])
    markers = payload["markers"]
    assert {"meta", "command", "retake", "highlight"} == {m["type"] for m in markers}
    assert sum(len(m.get("links", [])) for m in markers) == 2
    assert not any(x["instruction"] in (folder / "final.srt").read_text() for x in data["directives"])
    print("Passed", len(markers), "markers")
    export = root / "exported.json"
    revision = html.split('revision="')[1].split('"')[0]
    answers = [
        dict(id=m["id"], status=["approved", "rejected", "pending"][i % 3], note="Review this")
        for i, m in enumerate(markers)
    ]
    cmd = [
        "uv",
        "run",
        str(here.parent / "scripts/talk.py"),
        "apply-review",
        str(root),
        "--decisions",
        str(export),
    ]
    before = (d / "edl.json").read_bytes()
    atom(export, dict(revision=revision, decisions=answers))
    subprocess.run(cmd, check=True)
    record = folder / "review_decisions.json"
    saved = read(record)
    assert saved["decisions"] == [dict(a, marker=m) for a, m in zip(answers, markers)]
    atom(export, dict(revision="stale", decisions=answers))
    failed = subprocess.run(cmd, capture_output=True, text=True)
    assert failed.returncode and "Review revision" in failed.stderr
    assert read(record) == saved and (d / "edl.json").read_bytes() == before
    print("Markdown log and review import passed")
