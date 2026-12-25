# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Classify timed utterances and turn spoken directions into reviewable edits."""

import re

import llm
from backend import atom, read
from media import length

KINDS = ("content", "retake", "meta", "command")
ACTIONS = (
    "none",
    "remove",
    "highlight",
    "title",
    "b-roll",
    "zoom",
    "subtitle",
    "reorder",
    "layout",
    "note",
)
RULES = [
    (
        "layout",
        r"(?:(?:show|switch to|use|cut to) (?:the |my )?(?:screen|camera|face|slides?|picture.in.picture|pip|side.by.side)\b|切到屏幕|切到镜头|切到画中画)",
    ),
    ("remove", r"cut that|remove (?:the )?(?:previous|last) take|剪掉刚才|删掉上一段"),
    ("highlight", r"mark (?:this|that|a highlight)|highlight this|标记高光|标记重点"),
    ("title", r"(?:put|add|insert).*title card|加标题|加个标题"),
    ("b-roll", r"(?:put|add|insert).*b.roll|插入素材"),
    ("zoom", r"zoom in|放大这里"),
    ("subtitle", r"(?:fix|change|replace|correct).*subtitle|修改字幕|改字幕"),
    ("reorder", r"move .*?(?:before|after)|把.*移到"),
    ("note", r"cut this|redo the intro|let me redo|director.s note|重做开头|这段重录"),
]
VOICE = r"^(?:(?:hey|ok|hello)[ ,]+)?(?:voice (?:tool|assistant|editor)|assistant|editor)\b|^(?:你好[，, ]*)?(?:语音助手|語音助手|语音编辑器)|^(?:rewrite|replace|delete) (?:the |that )?(?:last |previous )?(?:sentence|paragraph|line)"


def guess(text, multi=False):
    voice = bool(re.search(VOICE, text, re.I))
    for action, pattern in RULES:
        if action == "layout" and not multi:
            continue
        if (
            re.search(pattern, text, re.I)
            if voice
            else re.match(r"^(?:please |请)?(?:" + pattern + ")", text, re.I)
        ):
            return ("command" if voice else "meta", action)
    if voice:
        return "command", "note"
    if re.search("重[来來录錄]|重新[说說]|start over|scratch that|let me try again", text, re.I):
        return "retake", "none"
    return "content", "none"


def classify(rows, multi=False):
    def valid(reply):
        items = reply["items"]
        return (
            isinstance(items, list)
            and len(items) == len(rows)
            and all(
                x["id"] == r["id"]
                and x["kind"] in KINDS
                and x["action"] in ACTIONS
                and (multi or x["action"] != "layout")
                and (x["action"] == "none") == (x["kind"] in ("content", "retake"))
                and x["target"] in ("preceding", "following", "named")
                and isinstance(x["section"], str)
                and (x["target"] != "named" or x["section"].strip())
                and type(x["confidence"]) in (int, float)
                and 0 <= x["confidence"] <= 1
                for x, r in zip(items, rows)
            )
        )

    task = 'Classify each utterance in order. Return {"items":[{"id":"s1","kind":"content","action":"none","target":"preceding","section":"","confidence":0.9}]}. Kinds: content, retake (false start), meta (director notes), command (live voice tool). For meta and command parse action from remove, highlight, title, b-roll, zoom, subtitle, reorder, note. Otherwise use none. Target preceding, following or named (supply section). Confidence 0 to 1. Logs are context only.'
    if multi:
        task += " Also allow action layout. Show screen, camera, pip or side-by-side here targets following."
    answer = llm.ask(
        task,
        rows,
        valid,
    )
    if answer:
        for r, x in zip(rows, answer["items"]):
            r.update({k: x[k] for k in ("kind", "action", "target", "section", "confidence")})
        return
    for r in rows:
        text = r["text"]
        kind, action = guess(text, multi)
        named = re.search(r"redo (?:the )?(.+)|move (.+?) (?:before|after)|把(.+?)移到", text, re.I)
        section = next(filter(bool, named.groups())) if named else ""
        target = (
            "named"
            if section
            else "following"
            if action == "layout" or re.search(r"\bnext\b|下一", text, re.I)
            else "preceding"
        )
        r.update(
            kind=kind,
            action=action,
            target=target,
            section=section,
            confidence=0.95 if action in ("remove", "highlight") else 0.7,
        )


def log_path(src):
    choices = [src.with_name(src.name + ".edits." + ext) for ext in ("json", "md")]
    if any(p.is_symlink() for p in choices) or all(p.exists() for p in choices):
        raise ValueError("Provide one ordinary JSON or Markdown log per recording")
    return next((p for p in choices if p.exists()), None)


def events_for(src):
    path = log_path(src)
    if not path:
        return []
    if path.suffix == ".json":
        items = read(path)
        if not isinstance(items, list):
            raise ValueError("Expected an array of live edits")
        return items
    events = []
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = re.fullmatch(r"(?:[-*+]\s+)?(?:\[([\d:.]+)s?\]\s*:?\s+|([\d:.]+)s?\s*:\s+)(.+)", line)
        stamp = (match[1] or match[2]) if match else ""
        if not re.fullmatch(r"(?:\d+:)?(?:[0-5]?\d:)?\d+(?:\.\d+)?", stamp):
            raise ValueError(f"Invalid live edit on line {number}")
        parts = list(map(float, stamp.split(":")))
        if any(x >= 60 for x in parts[1:]):
            raise ValueError(f"Invalid clock on line {number}")
        seconds = sum(x * 60**i for i, x in enumerate(reversed(parts)))
        events.append(dict(time=seconds, edit=match[3].strip()))
    return events


def analyze(src, folder, multi=False):
    duration = length(src) / 60
    events = events_for(src)
    rows = []
    cursor = 0
    for segment in read(folder / "transcript_a.json"):
        group = []
        for w in segment["words"]:
            if group and (
                re.search(r"[.!?。！？]$", group[-1]["word"].strip())
                or w["start"] - group[-1]["end"] > 0.45
            ):
                rows.append(group)
                group = []
            group.append(w)
        if group:
            rows.append(group)
    spans = []
    for group in rows:
        start = max(cursor, group[0]["start"])
        end = min(duration, group[-1]["end"])
        if end <= start:
            raise ValueError("Check overlapping utterances")
        if start > cursor:
            spans.append(dict(kind="silence", start=cursor, end=start))
        text = re.sub(r"(?<=[一-鿿]) +(?=[一-鿿])", "", " ".join(w["word"].strip() for w in group))
        spans.append(dict(start=start, end=end, text=text, log=[]))
        cursor = end
    if cursor < duration:
        spans.append(dict(kind="silence", start=cursor, end=duration))
    for i, r in enumerate(spans):
        r["id"] = f"s{i + 1}"
    speech = [r for r in spans if "text" in r]
    for e in events:
        if not 0 <= e["time"] <= duration or not e["edit"].strip():
            raise ValueError("Invalid live edit")
        if speech:
            match = min(speech, key=lambda r: max(r["start"] - e["time"], e["time"] - r["end"], 0))
            match["log"].append(e)
    for i in range(0, len(speech), 40):
        classify(speech[i : i + 40], multi)
    directives = []
    for i, r in enumerate(speech):
        if r["kind"] not in ("meta", "command"):
            continue
        candidates = speech[i + 1 :] if r["target"] == "following" else reversed(speech[:i])
        target = (
            None
            if r["target"] == "named"
            else next((v for v in candidates if v["kind"] in ("content", "retake")), None)
        )
        applied = bool(
            target
            and r["confidence"] >= 0.9
            and r["action"] in ("remove", "highlight")
            and r["target"] == "preceding"
            and (
                r["action"] != "remove"
                or re.fullmatch(
                    r"(?:please |请)?(?:cut that|remove (?:the )?(?:previous|last) take|剪掉刚才(?:那段)?|删掉上一段)[.!。！ ]*",
                    r["text"],
                    re.I,
                )
            )
        )
        directives.append(
            dict(
                id=r["id"],
                instruction=r["text"],
                start=r["start"],
                end=r["end"],
                kind=r["kind"],
                action=r["action"],
                target=r["target"],
                section=r["section"],
                span=target["id"] if target else None,
                confidence=r["confidence"],
                applied=applied,
                log=r["log"],
            )
        )
    data = dict(spans=spans, directives=directives, events=events)
    atom(folder / "directives.json", data)
    return data


def cuts(data):
    spans = {s["id"]: s for s in data["spans"]}
    required = {s["id"] for s in spans.values() if s["kind"] in ("command", "meta")}
    if required != {r["id"] for r in data["directives"]}:
        raise ValueError("Check directive IDs")
    result = {}
    for r in data["directives"]:
        s = spans[r["id"]]
        if any(s[k] != r[k] for k in ("start", "end", "kind")):
            raise ValueError("Check directive interval")
        for key in [r["id"]] + ([r["span"]] if r["applied"] and r["action"] == "remove" else []):
            v = spans[key]
            result[(v["start"], v["end"])] = r["instruction"]
    return result


def link(markers, folder, edl, offset, source):
    data = read(folder / "directives.json")
    spans = {s["id"]: s for s in data["spans"]}

    def clock(frame):
        return (offset + sum(max(0, min(frame, c["f1"]) - c["f0"]) for c in edl["clips"])) / 60

    def find(s, kind):
        a, b = round(s["start"] * 60), round(s["end"] * 60)
        for m in markers:
            if (
                m["source"] == source
                and m["type"] == "retake"
                and round(m["sourceStart"] * 60) == a
                and round(m["sourceEnd"] * 60) == b
            ):
                return m
        m = dict(
            id=f"edit-{len(markers)}",
            type=kind,
            source=source,
            start=clock(a),
            end=clock(b),
            sourceStart=s["start"],
            sourceEnd=s["end"],
            before=s["text"],
            after="",
            reason=s["text"],
        )
        markers.append(m)
        return m

    for r in data["directives"]:
        m = find(spans[r["id"]], r["kind"])
        m.update(type=r["kind"], directive=r, links=[])
        if r["applied"] and r["action"] in ("highlight", "remove"):
            target = spans[r["span"]]
            effect = find(target, "highlight" if r["action"] == "highlight" else "retake")
            if r["action"] == "highlight" and effect["start"] == effect["end"]:
                r["applied"] = False
                continue
            effect["reason"] = r["instruction"]
            m["links"].append(effect["id"])
        elif r["applied"]:
            if not r.get("links"):
                raise ValueError("Supply marker links for the applied directive")
            m["links"] = r["links"]
