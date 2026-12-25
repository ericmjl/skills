# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Build a frame-based edit list and contiguous subtitle clock."""

import math
import re
import unicodedata

FPS = 60
SAMPLES = 800
CUE_MAX = 36


def merge(spans, gap=0):
    out = []
    for a, b in sorted(spans):
        if b <= a:
            continue
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def normalize(t):
    return "".join(x.casefold() for x in t if x.isalnum())


def punctuate(source):
    words = [dict(w) for w in source["words"] if w["text"].strip()]
    text = source["text"]
    i = 0
    for w in words:
        token = w["text"].strip()
        idx = text.casefold().find(token.casefold(), i)
        if idx >= i:
            i = idx + len(token)
            p = re.match(r"[\s，。！？、；：,.!?:;…]*", text[i:]).group()
            w["text"] = token + p.strip()
            i += len(p)
    return words


def concat_text(left, right):
    space = " " if re.search(r"[a-zA-Z0-9,.!?;:]$", left) and re.match(r"[a-zA-Z0-9]", right) else ""
    return left + space + right


def timeline(vad, transcript_b, transcript_a, decisions, length, audible=None):
    if decisions.get("skip"):
        return dict(clips=[], words=[], warnings=[], frames=0)
    windows = []
    for seg in vad:
        a, b = seg["start"], seg["end"]
        windows.append([max(0, round((a - 0.10) * FPS)), min(length, round((b + 0.15) * FPS))])
    if windows:
        windows[-1][1] = min(length, round((vad[-1]["end"] + 0.45) * FPS))
    words = punctuate(transcript_b)
    if not words:
        raise ValueError("No aligned speech. Inspect the recording before skipping this take.")
    warnings = []
    if normalize(transcript_b["text"]) != normalize("".join(w["text"] for w in words)):
        warnings.append("Alignment text differs from the transcript. Check for omitted words.")
    # Align to original speech before subtracting reviewed failed takes.
    base = merge(windows)
    extra = []
    for w in words:
        a, b = w["start"], w["end"]
        if not math.isfinite(a + b) or b < a or a < 0 or b > length / FPS + 0.15:
            raise ValueError("Invalid ASR timestamps")
        if not any(x / FPS <= a and b <= y / FPS for x, y in base):
            extra.append(
                [max(0, math.floor((a - 0.04) * FPS)), min(length, math.ceil((b + 0.04) * FPS))]
            )
            if not any(x / FPS <= b and y / FPS >= a for x, y in base):
                warnings.append("ASR outside VAD at %.3f. Check the original speech." % a)
    # Test containment, not intersection. A visible suffix is not a whole word.
    known = merge(base + extra)
    repairs = []
    quiet = []
    for seg in transcript_a:
        for u in seg.get("words", []):
            if not normalize(u["word"]):
                continue
            a, b = u["start"], u["end"]
            if not math.isfinite(a + b) or b < a or a < 0 or b > length / FPS + 0.15:
                raise ValueError("Invalid ASR timestamps")
            if b <= a or any(x <= a * FPS and b * FPS <= y for x, y in known):
                continue
            covered = sum(max(0, min(y, b * FPS) - max(x, a * FPS)) for x, y in known)
            if covered and audible:
                gaps = []
                cursor = a
                for x, y in known:
                    if y / FPS <= cursor:
                        continue
                    if x / FPS >= b:
                        break
                    if x / FPS > cursor:
                        gaps.append((cursor, x / FPS))
                    cursor = max(cursor, y / FPS)
                if cursor < b:
                    gaps.append((cursor, b))
                if gaps and not any(audible(lo, hi) for lo, hi in gaps):
                    quiet.append([a, b])
                    continue
            if covered and b - a - covered / FPS > 0.30:
                warnings.append("Check extended ASR timing at %.3f: %s" % (a, u["word"]))
                continue
            if not covered:
                warnings.append("ASR-only speech at %.3f: %s" % (a, u["word"]))
            else:
                repairs.append(
                    dict(
                        word=u["word"],
                        start=a,
                        end=b,
                        recovered_ms=round(1000 * (b - a - covered / FPS)),
                    )
                )
            extra.append(
                [max(0, math.floor((a - 0.04) * FPS)), min(length, math.ceil((b + 0.04) * FPS))]
            )
    if re.search(
        "重[来來]|重[录錄]|重新[说說]|再[说說]一遍|startover|saythatagain|letmetryagain",
        normalize(transcript_b["text"] + " " + "".join(s["text"] for s in transcript_a)),
    ):
        warnings.append("Review restart markers in context, including adjacent files.")

    def spans(key):
        out = []
        for pair in decisions.get(key, []):
            a, b = pair
            if not (0 <= a < b <= length / FPS + 0.15):
                raise ValueError("Bad source range: " + str(pair))
            out.append([round(a * FPS), min(length, round(b * FPS))])
        return merge(out)

    marked = decisions.get("term_hits", [])
    guarded = [
        [max(0, math.floor((t["start"] - 0.05) * FPS)), min(length, math.ceil((t["end"] + 0.05) * FPS))]
        for t in marked
        if 0 <= t["start"] < t["end"] <= length / FPS + 0.15
        and not (t.get("model") == "transcript_a" and [t["start"], t["end"]] in quiet)
    ]
    keeps = merge(base + extra + guarded + spans("protect"))
    for x, y in spans("remove"):
        kept = []
        for a, b in keeps:
            if a < x:
                kept.append([a, min(b, x)])
            if y < b:
                kept.append([max(a, y), b])
        keeps = merge(kept)
    if not keeps:
        raise ValueError("Review an empty cut and explicitly skip the file if intentional.")
    clips = []
    total = 0
    for a, b in keeps:
        clips.append(dict(f0=a, f1=b, dst=total))
        total += b - a
    mapped = []
    for w in words:
        a, b = w["start"] * FPS, w["end"] * FPS
        center = (a + b) * 0.5
        overlaps = [max(0, min(b, c["f1"]) - max(a, c["f0"])) for c in clips]
        if any(overlaps) and max(overlaps) < b - a - 0.5:
            warnings.append("Review partial word at %.3f: %s" % (a / FPS, w["text"]))
        for seg in clips:
            if seg["f0"] <= center < seg["f1"]:
                if a < seg["f0"] - 0.5 or b > seg["f1"] + 0.5:
                    warnings.append("Review boundary through a word at %.3f" % (a / FPS))
                x = max(a, seg["f0"]) - seg["f0"] + seg["dst"]
                y = min(b, seg["f1"]) - seg["f0"] + seg["dst"]
                mapped.append(dict(text=w["text"], start=x / FPS, end=y / FPS))
                break
        else:
            if not any(x <= center < y for x, y in spans("remove")):
                raise ValueError("Unaccounted word at %.3f" % (center / FPS))
    return dict(
        clips=clips,
        words=mapped,
        warnings=warnings,
        frames=total,
        source_frames=length,
        term_hits=marked,
        word_guards=repairs,
        silent_overhangs=quiet,
        removed=spans("remove"),
    )


def width(text):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def cues(edl):
    result = []
    line = ""
    start = last = 0
    for word in edl["words"]:
        t = word["text"].strip()
        if not t:
            continue
        a, b = word["start"], word["end"]
        if line and (
            a - last > 0.55
            or width(concat_text(line, t)) > CUE_MAX
            or b - start > 5.8
            or re.search(r"[。！？!?]$", line)
            or (width(line) >= 22 and re.search(r"[，,；;]$", line))
        ):
            result.append([start, last, line])
            line = ""
        if not line:
            start = a
        last = max(last, b)
        line = concat_text(line, t)
    if line:
        result.append([start, last, line])
    if not result:
        raise ValueError("Missing caption cues for a kept recording")
    return result


def stamp(ms):
    return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)


def subtitles(parts):
    entries = []
    offset = 0
    for part in parts:
        if not part["frames"]:
            continue
        for a, b, t in cues(part):
            entries.append([round(1000 * (offset / FPS + a)), round(1000 * (offset / FPS + b)), t])
        offset += part["frames"]
    if not entries:
        raise ValueError("Empty timeline")
    limit = round(offset * 1000 / FPS)
    cleaned = []
    for a, b, t in entries:
        if cleaned and a - cleaned[-1][0] < 180:
            cleaned[-1][1] = max(cleaned[-1][1], b)
            cleaned[-1][2] = concat_text(cleaned[-1][2], t)
        else:
            cleaned.append([a, b, t])
    result = []
    prev = 0
    for i, (a, b, t) in enumerate(cleaned):
        ceiling = cleaned[i + 1][0] if i + 1 < len(cleaned) else limit
        end = min(ceiling, max(a + 350, b + 55))
        if not prev <= a < end <= limit:
            raise ValueError("Non-monotonic or out-of-bounds SRT")
        result.append(f"{i + 1}\n{stamp(a)} --> {stamp(end)}\n{t}\n\n")
        prev = end
    return "".join(result)
