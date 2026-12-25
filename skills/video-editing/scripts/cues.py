# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Draft written English cues from the recognized timing of the actual voice."""

import re
from difflib import SequenceMatcher

from english import differences, numeric_content, tokens


def label(ms):
    seconds, ms = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{ms:03d}"


def to_ms(value):
    h, m, s, ms = map(int, re.split("[:,]", value))
    if m > 59 or s > 59:
        raise ValueError("Invalid timestamp")
    return ((h * 60 + m) * 60 + s) * 1000 + ms


def check_srt(text, duration):
    last = 0
    for n, block in enumerate(re.split(r"\n\s*\n", text.strip()), 1):
        lines = block.splitlines()
        if len(lines) < 3 or lines[0] != str(n) or not "".join(lines[2:]).strip():
            raise ValueError(f"Invalid cue {n}")
        if len(lines) > 4 or any(len(line) > 42 for line in lines[2:]):
            raise ValueError(f"Caption {n} exceeds two lines of 42 characters")
        clock = r"(\d{2,}:\d\d:\d\d,\d{3})"
        match = re.fullmatch(clock + " --> " + clock, lines[1])
        if not match:
            raise ValueError("Invalid SRT time range")
        start, end = map(to_ms, match.groups())
        if not last <= start < end <= round(duration * 1000):
            raise ValueError(f"Overlapping or out-of-bounds cue {n}")
        last = end


WEAK = set(
    (
        "the and a an their this that those these my its so your his our to on for it as at by "
        "from of than is are each more another can could would will might after how in about over under"
    ).split()
)
BREAK = set(
    (
        "and but if when because as while that so where whether how why which then before after "
        "since though or now yet with"
    ).split()
)


def penalty(words, n):
    tail = words[n - 1].lower().rstrip("\"'”)]")
    if n == len(words) or tail.endswith((".", "?", "!")):
        return 0
    if tail.endswith((",", ":", ";")):
        return 0.4
    if tail in WEAK or (tail[:1].isdigit() and words[n][0].isalpha()):
        return 4.5
    return 1.1 if words[n].lower() in BREAK else 2.2


def split_lines(words):
    line = " ".join(words)
    if len(line) <= 42:
        return 0, line
    options = []
    for pos in range(1, len(words)):
        left, right = " ".join(words[:pos]), " ".join(words[pos:])
        if max(len(left), len(right)) <= 42:
            diff = len(left) - len(right)
            cost = abs(diff) * 0.065 + penalty(words, pos) * 0.55 + max(0, diff) * 0.025
            options.append((cost, left + "\n" + right))
    return min(options) if options else (0, None)


def boundaries(display, heard, start, stop):
    # Use reliable word matches as anchors. Interpolate spoken/display expansions.
    def at(word):
        return start + round(1000 * float(word["start"]))

    first = min(stop - 1, max(start, at(heard[0]) - 60))
    last = max(first + 1, stop - 180, min(stop, start + round(1000 * float(heard[-1]["end"])) + 140))
    if last - first < min(1350, stop - start):
        first, last = start, stop
    anchors = {0: first, len(display): last}
    before = first
    seq = SequenceMatcher(
        None,
        [tuple(tokens(w)) for w in display],
        [tuple(tokens(w["word"])) for w in heard],
        autojunk=False,
    )
    for a, b, count in seq.get_matching_blocks():
        for j in range(count):
            point = at(heard[b + j])
            if a + j and before < point < last:
                anchors[a + j] = before = point
    times = [first] * (len(display) + 1)
    keys = sorted(anchors)
    for a, b in zip(keys, keys[1:]):
        for k in range(a, b + 1):
            times[k] = anchors[a] + round((k - a) * (anchors[b] - anchors[a]) / (b - a))
    return times


def segment(words, times):
    best = {0: (0, [])}
    for a in range(len(words)):
        if a not in best:
            continue
        for b in range(a + 1, len(words) + 1):
            phrase = words[a:b]
            length = len(" ".join(phrase))
            if length > 85:
                break
            seconds = (times[b] - times[a]) / 1000
            if seconds <= 0 or seconds > 8:
                continue
            line_cost, lines = split_lines(phrase)
            if not lines:
                continue
            cross = sum(w.endswith((".", "?", "!")) for w in phrase[:-1])
            cost = best[a][0] + 2.5 + line_cost * 0.5 + penalty(words, b) + cross * 1.8
            cost += max(0, length / seconds - 19) ** 2 * 0.22 + max(0, 1.35 - seconds) ** 2 * 16
            cost += max(0, seconds - 5.25) ** 2 * 6 + max(0, 21 - length) * 0.16
            if seconds < 0.85:
                cost += 1000
            if b not in best or cost < best[b][0]:
                best[b] = (cost, best[a][1] + [(times[a], times[b], lines)])
    return best.get(len(words), (None, []))[1]


def draft(units, results, timing=None):
    frames = 0
    report, cues = [], []
    for u, result in zip(units, results, strict=True):
        words = [w for w in result["words"] if w["word"].strip()]
        samples = result["samples"]
        if not words or not result["transcript"].strip() or result["rate"] != 24000 or samples <= 0:
            raise ValueError("Missing recognition or audio: " + u["id"])
        n = (samples + 399) // 400
        start = round(1000 * frames / 60)
        stop = round(1000 * (frames + n) / 60)
        issues = differences(u["spoken"], result["transcript"])
        if numeric_content(u["spoken"]) != numeric_content(u["display"]):
            issues.append({"check_display_numbers": u["display"]})
        display = u["display"].split()
        times = boundaries(display, words, start, stop)
        parts = segment(display, times)
        if not parts:
            raise ValueError("Review word timing or split long display tokens: " + u["id"])
        if " ".join(" ".join(s.split()) for unused, unused, s in parts) != " ".join(display):
            raise ValueError("Caption text mismatch: " + u["id"])
        for left, right, lines in parts:
            if right - left < 850 or right - left > 6500 or len(lines) * 1000 > 22 * (right - left):
                issues.append({"timing_review": len(cues) + 1})
            cues.append(f"{len(cues) + 1}\n{label(left)} --> {label(right)}\n" + lines)
        report.append(
            dict(
                id=u["id"],
                source_start=u["start"],
                english_start=frames / 60,
                english_end=(frames + n) / 60,
                samples=samples,
                frames=n,
                spoken=u["spoken"],
                display=u["display"],
                heard=result["transcript"],
                generation=result.get("generation", {}),
                review=issues,
            )
        )
        if timing is not None:
            n = timing[len(report) - 1]["frames"]
            if n * 400 < samples:
                raise ValueError("Screen schedule cuts speech")
            report[-1].update(frames=n, english_end=(frames + n) / 60)
        frames += n
    srt = "\n\n".join(cues) + "\n"
    check_srt(srt, frames / 60)
    return report, srt
