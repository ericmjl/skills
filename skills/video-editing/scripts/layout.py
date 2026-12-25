# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy"]
# ///
"""Choose shots on the cut clock. Compose synchronized views before switching."""

import re
from collections import Counter
from pathlib import Path

import llm
import screen
from backend import read
from multitrack import aligned
from timeline import FPS


def request(text):
    for name, pattern in [
        ("side-by-side", r"side.by.side|并排"),
        ("pip", r"picture.in.picture|\bpip\b|画中画"),
        ("screen", r"screen|display|slides?|屏幕"),
        ("camera", r"camera|face|镜头"),
    ]:
        if re.search(pattern, text, re.I):
            return name


def decide(batch, options):
    def valid(reply):
        rows = reply["shots"]
        return (
            isinstance(rows, list)
            and len(rows) == len(batch)
            and all(
                x["start"] == y["start"] and x["layout"] in options and llm.line(x["reason"])
                for x, y in zip(rows, batch)
            )
        )

    answer = llm.ask(
        "Choose one layout per interval in order from "
        + str(options)
        + ". Favor camera for direct address, screen for detailed slides/code, pip for demos, "
        "side-by-side for comparisons. Activity is the changed fraction of the screen. "
        'Honor director instructions. Return {"shots":[{"start":0,"layout":"camera","reason":"Greeting"}]}.',
        batch,
        valid,
    )
    for i, row in enumerate(batch):
        text = row["text"]
        if answer:
            choice = answer["shots"][i]
            name, why = choice["layout"], choice["reason"]
        elif re.search("compare|side.by.side|对比|并排", text, re.I):
            name, why = "side-by-side", "Compare both views."
        elif re.search(
            r"look at this|code|slide|screen|chart|terminal|代码|屏幕|幻灯片|看这里", text, re.I
        ):
            name, why = "screen", "Show the detail under discussion."
        elif re.search("welcome|talk to camera|thank you|欢迎|谢谢", text, re.I):
            name, why = "camera", "Address the audience."
        elif row["activity"] > 0.01:
            name, why = "pip", "Keep the speaker visible during screen activity."
        else:
            name, why = "camera", "Focus on the speaker."
        for note in row["instructions"]:
            if request(note["text"]) in options:
                name, why = request(note["text"]), note["text"]
                row["directive"] = note["id"]
        row.update(
            layout=name if name in options else options[0],
            reason=why if name in options else "Only available view.",
        )


def plan(raw, config, tracks, edl, decisions):
    cameras = [v for v in tracks if v["role"] == "camera"]
    screens = [v for v in tracks if v["role"] == "screen"]
    activity = {v["file"]: screen.activity(raw / v["file"]) for v in screens}
    options = ["camera"] if cameras else ["screen"]
    if screens and cameras:
        options += ["screen", "pip", "side-by-side"]
    data = read("directives.json")
    targets = {s["id"]: s for s in data["spans"]}
    notes = []
    for note in data["directives"]:
        target = targets.get(note["span"])
        if target and note["action"] in ("layout", "note"):
            notes.append((round(target["start"] * FPS), note))
    boundaries = set()
    clips = edl["clips"]
    for c in clips:
        boundaries.add(c["dst"])
        for s in data["spans"]:
            t = round(s["start"] * FPS)
            if s["kind"] == "content" and c["f0"] < t < c["f1"]:
                boundaries.add(c["dst"] + t - c["f0"])
    minimum = round(config.get("minimum", 3) * FPS)
    starts = [0]
    for t in sorted(boundaries):
        if t - starts[-1] >= minimum and edl["frames"] - t >= minimum:
            starts.append(t)
    shots = []
    for a, b in zip(starts, starts[1:] + [edl["frames"]]):
        intervals = []
        for c in clips:
            x = c["f0"] + max(0, a - c["dst"])
            y = min(c["f1"], c["f0"] + b - c["dst"])
            if y > x:
                intervals.append([x, y])

        def score(v):
            def index(t):
                return max(0, round(2 * (t / FPS - v["offset"]) / (1 + v["drift_ppm"] / 1e6)))

            return max(
                (max(activity[v["file"]][index(x) : index(y)], default=0) for x, y in intervals),
                default=0,
            )

        view = max(screens, key=score, default=None)
        shots.append(
            dict(
                start=a,
                end=b,
                intervals=intervals,
                text=" ".join(w["text"] for w in edl["words"] if a <= w["start"] * FPS < b),
                instructions=[
                    dict(id=note["id"], text=note["instruction"])
                    for t, note in notes
                    if any(x <= t < y for x, y in intervals)
                ],
                activity=round(score(view), 4) if view else 0,
                camera=cameras[0]["file"] if cameras else None,
                screen=view["file"] if view else None,
            )
        )
    for i in range(0, len(shots), 30):
        batch = shots[i : i + 30]
        rows = [{k: s[k] for k in ("start", "text", "activity", "instructions")} for s in batch]
        decide(rows, options)
        for shot, row in zip(batch, rows):
            shot.update(row)
    overrides = decisions.get("layouts", {})
    if overrides and decisions.get("layout_clips") != clips:
        raise ValueError("Cuts changed. Review layout choices again.")
    if set(overrides) - {str(s["start"]) for s in shots}:
        raise ValueError("Unknown layout start frame")
    for shot in shots:
        override = overrides.get(str(shot["start"]))
        if override:
            for role in ("camera", "screen"):
                if role in override and override[role] not in [
                    v["file"] for v in tracks if v["role"] == role
                ]:
                    raise ValueError("Invalid view for " + role)
            if override["layout"] not in options:
                raise ValueError("Unavailable layout")
            if shot["layout"] != override["layout"]:
                shot.pop("directive", None)
            shot.update(
                {k: override[k] for k in ("layout", "camera", "screen") if k in override},
                reason="Reviewer choice.",
            )
    return dict(
        options=options,
        shots=shots,
        clips=clips,
        minimum=minimum,
        crossfade=round(config.get("crossfade", 0) * FPS),
        size=config.get("size", 0.28),
        corner=config.get("corner", "bottom-right"),
    )


def graph(raw, tracks, plan, edl, expr):
    def key(s):
        name = s["layout"]
        return (
            name,
            s["camera"] if name != "screen" else None,
            s["screen"] if name != "camera" else None,
        )

    views = list(dict.fromkeys(map(key, plan["shots"])))
    uses = Counter(f for name, c, s in views for f in (c, s) if f)
    args, lines = [], []
    inputs = {}
    for i, v in enumerate(tracks):
        file = v["file"]
        if file not in uses:
            continue
        index = len(args) // 2
        args.extend(["-i", raw / file])
        inputs[file] = [f"[t{i}x{j}]" for j in range(uses[file])]
        lines.append(
            f"[{index}:v:0]" + aligned(v) + f",trim=end_frame={edl['source_frames']},"
            f"select='{expr}',settb=1/60,setpts=N,format=yuv420p,split={uses[file]}"
            + "".join(inputs[file])
        )

    def fit(file, w, h, label):
        lines.append(
            inputs[file].pop() + f"scale={w}:{h}:force_original_aspect_ratio=decrease:"
            f"force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1[{label}]"
        )

    fade = plan["crossfade"] if len(views) > 1 else 0
    for i, (name, c, s) in enumerate(views):
        label = f"view{i}"
        if name in ("camera", "screen"):
            fit(c or s, 1920, 1080, label)
        elif name == "pip":
            fit(s, 1920, 1080, f"s{i}")
            size = plan["size"]
            fit(c, 2 * round(960 * size), 2 * round(540 * size), f"c{i}")
            x = "24" if "left" in plan["corner"] else "W-w-24"
            y = "24" if "top" in plan["corner"] else "H-h-24"
            lines.append(f"[s{i}][c{i}]overlay={x}:{y}[{label}]")
        else:
            fit(c, 960, 1080, f"c{i}")
            fit(s, 960, 1080, f"s{i}")
            lines.append(f"[c{i}][s{i}]hstack[{label}]")
        if fade:
            lines.append(f"[{label}]split[now{i}][old{i}]")

    # Both passes use the same frames. Delay only the switch, never the picture.
    def switch(prefix, delay):
        current = f"[{prefix}0]"
        for i, view in enumerate(views[1:], 1):
            enable = "+".join(
                f"between(n,{s['start'] + delay},{s['end'] + delay - 1})"
                for s in plan["shots"]
                if key(s) == view
            )
            out = f"[{prefix}out{i}]"
            lines.append(current + f"[{prefix}{i}]overlay=enable='{enable}'" + out)
            current = out
        return current

    if fade:
        now, old = switch("now", 0), switch("old", fade)
        starts = [
            s["start"] for prev, s in zip(plan["shots"], plan["shots"][1:]) if key(prev) != key(s)
        ]
        # Evaluate the time expression on a tiny mask, not on every HD pixel.
        weight = "+".join(f"between(N,{t},{t + fade - 1})*({t + fade}-N)" for t in starts)
        value = f"'255*({weight})/{fade}'"
        lines.append(
            f"nullsrc=size=4x4:rate=60,trim=end_frame={edl['frames']},"
            f"geq=lum={value}:cb={value}:cr={value},scale=1920:1080[mask]"
        )
        lines.append(now + old + "[mask]maskedmerge[out]")
    else:
        lines.append(switch("view", 0) + "null[out]")
    Path("views.txt").write_text(";\n".join(lines))
    return args
