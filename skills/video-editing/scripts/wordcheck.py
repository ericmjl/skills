# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Compare both source word clocks against fresh, unprompted audio recognition."""

import math
import re
import unicodedata
from bisect import bisect_left
from collections import defaultdict

from timeline import FPS, normalize

VERSION = 1
NEAR = 0.38
RETRY_FRAMES = 6


def tokens(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return re.findall(r"[a-z0-9]+|[^\W_]", text)


def transcript(transcript_a):
    return [
        (u["start"], u["end"], u["word"])
        for s in transcript_a
        for u in s.get("words", [])
        if normalize(u["word"])
    ]


def evidence(edl, transcript_b, transcript_a):
    """Return expected retained speech near both sides of every edit in source time."""
    clips = edl["clips"]
    stops = [c["f1"] for c in clips]
    checks = []
    for model, words in [
        ("transcript_a", transcript(transcript_a)),
        ("transcript_b", [(w["start"], w["end"], w["text"]) for w in transcript_b["words"]]),
    ]:
        for a, b, text in words:
            if not tokens(text) or b < a:
                continue
            left, right = a * FPS, b * FPS
            i = bisect_left(stops, left)
            overlaps = []
            while i < len(clips) and clips[i]["f0"] <= right:
                c = clips[i]
                n = min(c["f1"], right) - max(c["f0"], left)
                if n > 1e-6 or (a == b and c["f0"] <= left < c["f1"]):
                    overlaps.append((n, i))
                i += 1
            if not overlaps:
                if any(x - 0.5 <= left and right <= y + 0.5 for x, y in edl.get("removed", [])):
                    continue
                i = bisect_left(stops, left)
                at = clips[i]["dst"] if i < len(clips) else edl["frames"]
                checks.append(
                    dict(
                        model=model,
                        word=text.strip(),
                        source=[a, b],
                        at=round(at / FPS, 4),
                        edges=[],
                        split=True,
                        missing=True,
                    )
                )
                continue
            unused, i = max(overlaps)
            c = clips[i]
            x, y = c["f0"], c["f1"]
            distances = [(left - x, "start", x), (y - right, "end", y)]
            sides = [(side, frame) for distance, side, frame in distances if distance <= NEAR * FPS]
            at = (c["dst"] + (max(left, x) + min(right, y)) * 0.5 - x) / FPS
            issue = len(overlaps) > 1 or left < x - 0.001 or right > y + 0.001
            if (
                model == "transcript_a"
                and issue
                and [a, b] in edl.get("silent_overhangs", [])
                and not any(x < right and y > left for x, y in edl.get("removed", []))
            ):
                issue = False
            checks.append(
                dict(
                    model=model,
                    word=text.strip(),
                    source=[a, b],
                    at=round(at, 4),
                    edges=sides,
                    split=issue,
                )
            )
    return checks


def compare(edl, transcript_b, transcript_a, post, crossing=None):
    all_rows = evidence(edl, transcript_b, transcript_a)
    expected = [r for r in all_rows if r["edges"] or r["split"]]
    occurrences = defaultdict(list)
    splits = {}
    for model in ("transcript_a", "transcript_b"):
        sequence = [r for r in all_rows if r["model"] == model and not r.get("missing")]
        for i, r in enumerate(sequence):
            word = "".join(tokens(r["word"]))
            occurrences[model, word].append(r["at"])
            if not re.fullmatch("[a-z0-9]+", word):
                continue
            units = [word]
            for j in range(i + 1, min(i + 5, len(sequence))):
                part = "".join(tokens(sequence[j]["word"]))
                if (
                    not re.fullmatch("[a-z0-9]+", part)
                    or sequence[j]["source"][0] - sequence[j - 1]["source"][1] > 0.25
                ):
                    break
                units.append(part)
                splits["".join(units)] = units[:]
    heard = sorted(transcript(post))
    if not heard and not expected:
        raise ValueError(
            "No words recognized in rendered speech. Inspect the audio before accepting it."
        )
    duration = edl["frames"] / FPS
    if any(not (math.isfinite(a + b) and 0 <= a <= b <= duration + 0.25) for a, b, unused in heard):
        raise ValueError("Invalid timestamps in post-cut ASR")
    misses = []
    matched = 0
    verified = []
    # Match equal tokens once per source model. A nearby repeated word must not mask a loss.
    observed = sorted(
        ((a + b) / 2, i, [unit for token in tokens(text) for unit in splits.get(token, [token])])
        for i, (a, b, text) in enumerate(heard)
        if tokens(text)
    )
    centers = [o[0] for o in observed]
    used = {"transcript_b": set(), "transcript_a": set()}
    for row in sorted(expected, key=lambda r: r["at"]):
        radius = min(1.4, 0.60 + (row["source"][1] - row["source"][0]) * 0.5)
        start = bisect_left(centers, row["at"] - radius)
        end = bisect_left(centers, row["at"] + radius + 0.0001)
        nearby = [
            (token, (i, j), t) for t, i, parts in observed[start:end] for j, token in enumerate(parts)
        ]
        goal = "".join(tokens(row["word"]))
        taken = used[row["model"]]
        choices = []
        for i, (unused, key, t) in enumerate(nearby):
            if key in taken:
                continue
            part = ""
            for j in range(i, len(nearby)):
                unit, k, last = nearby[j]
                if k in taken:
                    break
                part += unit
                if part == goal:
                    mid = (t + last) * 0.5
                    distance = abs(mid - row["at"])
                    if not any(
                        abs(other - mid) <= distance + 0.001 and other != row["at"]
                        for other in occurrences[row["model"], goal]
                    ):
                        choices.append((distance, i, j))
                    break
                if not goal.startswith(part):
                    break
        if choices:
            unused, i, j = min(choices)
            taken.update(k for unused, k, unused in nearby[i : j + 1])
        if row["split"]:
            why = "omitted_word" if row.get("missing") else "source_boundary"
        elif (
            crossing
            and re.search("[A-Za-z]", row["word"])
            and any(
                0 < f < edl["source_frames"]
                and abs(f / FPS - row["source"][0 if side == "start" else 1]) <= 0.16
                and crossing(f)
                for side, f in row["edges"]
            )
        ):
            why = "active_audio_at_cut"
        elif choices:
            matched += 1
            verified.append((row["model"], row["source"], normalize(row["word"])))
            continue
        else:
            why = "not_confirmed"
        misses.append(
            dict(
                row,
                reason=why,
                heard=" ".join(heard[i][2].strip() for unused, i, unused in observed[start:end]),
            )
        )
    return dict(
        version=VERSION,
        engine="ASR",
        input="clip.mov",
        edges=2 * len(edl["clips"]),
        frames=edl["frames"],
        checked=len(expected),
        matched=matched,
        confirmed=verified,
        issues=misses,
        guards=edl.get("word_guards", []),
    )


def enlarge(report, edl, decisions, audible):
    """A single local retry can use only original audio outside explicit deletions."""
    spans = set()
    removed = [(round(a * FPS), round(b * FPS)) for a, b in decisions.get("remove", [])]
    for item in report["issues"]:
        if item["split"]:
            continue
        a, b = item["source"]
        for side, f in item["edges"]:
            distance = a - f / FPS if side == "start" else f / FPS - b
            if not 0 <= distance <= 0.20:
                continue
            x, y = (
                (max(0, f - RETRY_FRAMES), f)
                if side == "start"
                else (f, min(edl["source_frames"], f + RETRY_FRAMES))
            )
            if x >= y or any(i < y and x < j for i, j in removed):
                continue
            if any(c["f0"] < y and x < c["f1"] for c in edl["clips"]):
                continue
            if audible(x, y, side):
                spans.add((x / FPS, y / FPS))
    return sorted(spans)


def improved(first, second, spans=()):
    def keys(report):
        return {(r["model"], tuple(r["source"]), normalize(r["word"])) for r in report["issues"]}

    fixed = keys(first) - keys(second)
    verified = {(model, tuple(source), term) for model, source, term in second["confirmed"]}
    if not (keys(second) < keys(first) and fixed <= verified):
        return False
    repaired_edges = {
        (side, f)
        for r in first["issues"]
        if (r["model"], tuple(r["source"]), normalize(r["word"])) in fixed
        for side, f in r["edges"]
    }
    return all(
        ("start", round(y * FPS)) in repaired_edges or ("end", round(x * FPS)) in repaired_edges
        for x, y in spans
    )
