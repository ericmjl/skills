"""Plan, verify and retain the last listening pass on the encoded full episode."""
import math
from pathlib import Path
import re
import tarfile
from tempfile import TemporaryDirectory

from action_audit import check_captions, decision, fingerprint, require
from cues import check_srt, to_ms
from final_probe import FPS, check_decode, schedule
from spark import HERE, digest, read, save
from worker import members


def chapters(metadata, duration):
    parts = re.split(r"(?m)^# Chapters[ \t]*$", metadata)
    require(len(parts) == 2, "Missing or repeated chapter section")
    result = []
    for line in parts[1].strip().splitlines():
        if not line.strip():
            continue
        m = re.fullmatch(r"(?:(\d+):)?(\d+):([0-5]\d)\s+(\S.*)", line.strip())
        require(m and (not m[1] or int(m[2]) < 60), "Invalid chapter: " + line)
        at = int(m[1] or 0)*3600 + int(m[2])*60 + int(m[3])
        require(at < duration and (not result or at > result[-1]["at"]),
                "Duplicate, reversed or out-of-range chapter")
        result.append(dict(at=at, title=m[4]))
    require(result and result[0]["at"] == 0, "Start chapters at 00:00")
    return result


def select(audit, plan, timing, quality, metadata, srt):
    """Anchor edge cases first, then distribute listening across the episode."""
    duration = audit["duration"]
    timeline = audit["timeline"]
    frames = sum(u["frames"] for u in timeline)
    require(abs(frames/FPS-duration) < .001, "Invalid episode clock")
    check_srt(srt, duration)
    check_captions(srt, audit)
    titles = chapters(metadata, duration)
    clips = []

    def add(first, stop, reason):
        a, b = max(0, math.floor(first*FPS)), min(frames, math.ceil(stop*FPS))
        require(a < b, "Sample outside the episode")
        for item in clips:
            if item["first"] <= a and b <= item["stop"]:
                item["reason"] += " / " + reason
                return
        clips.append(dict(first=a, stop=b, reason=reason))

    add(0, 12, "Opening")
    add(duration-12, duration, "Closing")
    for chapter in titles[1:]:
        add(chapter["at"]-5, chapter["at"]+8, "Chapter " + chapter["title"])
    end = 0
    for block in re.split(r"\n\s*\n", srt.strip()):
        start, stop = map(to_ms, block.splitlines()[1].split(" --> "))
        if start-end >= 1000:
            add(end/1000-2, min(start/1000+2, end/1000+16), "Caption gap")
        end = stop

    if duration-end/1000 >= 1:
        add(end/1000-2, min(duration, end/1000+10), "Trailing caption gap")

    uncertain = {mark["id"] for mark in quality["unchecked_anchors"]}
    candidates = []
    speeds = []
    for voice, spec, row in zip(timeline, plan["units"], timing["units"], strict=True):
        uid = voice["id"]
        a, b = voice["english_start"], voice["english_end"]
        for (x, p), (y, q) in zip(row["knots"], row["knots"][1:]):
            speeds.append(((y-x)*FPS/(q-p), a+(p+q)/(2*FPS), uid))
        rules = spec.get("actions", {})
        anchors = row.get("anchors", [])
        gaps = row.get("fixed", []) + row.get("matches", [])
        worst = max((abs(m["after"]) if m["after"] is not None else 10 for m in gaps), default=0)
        flagged = any("expected" in f or "check_display_numbers" in f for f in voice.get("review", []))
        reasons = []
        if rules.get("exclude"):
            reasons.append("Contrast or exclusion")
        if uid in uncertain:
            reasons.append("Uncertain pointer")
        if spec.get("revisit") or any(abs(m.get("prior", 0)) > 2 for m in gaps):
            reasons.append("Earlier finding")
        if re.search(r"\b(no|not|never|without|neither|nor|nothing|nobody|cannot)\b|n['’]t\b", voice["display"], re.I):
            reasons.append("Negation")
        if re.search(r"\d", voice["display"]):
            reasons.append("Number")
        if re.search(r"\d+\.\d+", voice["display"]):
            reasons.append("Decimal")
        if any(m["kind"] == "page" for m in anchors):
            reasons.append("Page")
        if rules:
            reasons.append("Object order")
        if flagged:
            reasons.append("Speech difference")
        if worst > 1:
            reasons.append("Reference offset")
        score = (len(reasons), worst, len(anchors))
        focus = a + anchors[0]["frame"]/FPS if anchors else (a+b)/2
        left = max(a-1, min(focus-6, b-19))
        right = min(left+22, max(left+10, b+2))
        candidates.append((score, uid, left, right, reasons))
        if rules.get("exclude") or uid in uncertain:
            start = a-1
            while start < b+2:
                stop = min(start+22, b+2)
                add(start, stop, uid + " " + ", ".join(reasons))
                if stop >= b+2:
                    break
                start = stop-1

    if speeds:
        _, center, uid = max(speeds)
        add(center-5, center+6, "Fastest screen movement " + uid)
    shortest = min(timeline, key=lambda v: v.get("visual_duration_ratio", 1))
    add(shortest["english_start"]-1, min(shortest["english_start"]+19,
        shortest["english_end"]+2), "Most compressed unit " + shortest["id"])

    # Sample at least one of every applicable risk type, then prefer compound risks.
    ranked = sorted(candidates, reverse=True)
    covered = {reason for _, uid, _, _, reasons in ranked
               if uid in uncertain or "Contrast or exclusion" in reasons for reason in reasons}
    target = max(len(clips), min(18, max(2, math.ceil(duration/30))))
    for must_cover in (True, False):
        for _, uid, left, right, reasons in ranked:
            if uid in uncertain or "Contrast or exclusion" in reasons:
                continue
            if must_cover:
                if not set(reasons)-covered:
                    continue
            elif len(clips) >= target:
                break
            elif any(min(c["stop"]/FPS, right)-max(c["first"]/FPS, left) > 3 for c in clips):
                continue
            add(left, right, uid + " " + (", ".join(reasons) or "Unit transition"))
            covered.update(reasons)
    return dict(frames=frames, chapters=titles, windows=sorted(clips, key=lambda v:v["first"]))


def prepare(state, audit, plan, metadata, srt):
    token = audit["token"]
    timing = read(state/f"sync-{token}.json")
    quality = read(state/f"sync-check-{token}.json")
    require(quality["token"] == token and not quality["audio"]["failed"] and
            [u["id"] for u in quality["audio"]["units"]] == [v["id"] for v in audit["timeline"]],
            "Incomplete decoded audio checks")
    return select(audit, plan, timing, quality, metadata, srt)


def capture(job, state, audit, plan, metadata, srt):
    request = prepare(state, audit, plan, metadata, srt)
    token = audit["token"]
    folder = state/f"final-check-{token}"
    require(not folder.is_symlink(), "Linked final evidence directory")
    folder.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=state) as tmp:
        tmp = Path(tmp)
        windows = [dict(first=w["first"], stop=w["stop"]) for w in request["windows"]]
        save(tmp/"request.json", dict(frames=request["frames"], windows=windows))
        job.put(tmp/"request.json", "final-request.json")
        job.put(HERE/"final_probe.py", "final_probe.py")
        job.shell("ulimit -c 0 && python3 -IB final_probe.py")
        job.get("final-decode.json", tmp/"decode.json")
        scan = read(tmp/"decode.json")
        check_decode(scan, request["frames"])
        items = schedule(request["frames"], request["windows"], scan)
        job.get("final-clips.tar", tmp/"clips.tar")
        allowed = {key+"."+ext for key in items for ext in ("jpg", "wav")}
        with tarfile.open(tmp/"clips.tar", "r:") as archive:
            files = members(archive, allowed)
            require(set(files) == allowed, "Missing final listening or screen evidence")
            for key, item in items.items():
                for ext in ("wav", "jpg"):
                    name = key+"."+ext
                    dst = folder/name
                    require(not dst.is_symlink(), "Linked final sample")
                    with archive.extractfile(files[name]) as src:
                        buf = src.read()
                    require(len(buf) == files[name].size, "Incomplete final sample")
                    path = tmp/name
                    path.write_bytes(buf)
                    path.replace(dst)
                    item[ext] = digest(dst)
    return dict(token=token, request=request, decode=scan, items=items,
                timing=digest(state/f"sync-{token}.json"), audit=fingerprint(audit), plan=fingerprint(plan))


def verify_records(state, token, report):
    require(re.fullmatch(r"dub-[0-9a-f]{32}", report["cleanup_verified"]),
            "Missing final job cleanup receipt")
    for name, field in ((f"{token}.json", "encoding_hash"), (f"sync-{token}.json", "timing")):
        path = state/name
        require(path.is_file() and not path.is_symlink() and digest(path) == report[field],
                "Missing or changed final record: " + name)


def seal(state, receipt, report):
    token = receipt["token"]
    require(report["decode"]["mp4"] == receipt["hashes"]["mp4"], "Final decode is for another video")
    verify_records(state, token, report)
    report["outputs"] = receipt["hashes"]
    receipt["final_hash"] = fingerprint(report)
    save(state/f"final-review-{token}.json", report)


def release(state, receipt):
    token = receipt["token"]
    report = read(state/f"final-review-{token}.json")
    require(report.get("token") == token and receipt.get("final_hash") == fingerprint(report) and
            report["outputs"] == receipt["hashes"] and
            report["decode"]["mp4"] == receipt["hashes"]["mp4"], "Stale final check")
    verify_records(state, token, report)
    audit, plan = read(state/"review.json"), read(state/"plan.json")
    require(report["audit"] == fingerprint(audit) and report["plan"] == fingerprint(plan),
            "Final timeline or plan changed")
    request = prepare(state, audit, plan, (state/f"{token}.md").read_text(encoding="utf-8"),
                      (state/f"{token}.srt").read_text(encoding="utf-8-sig"))
    require(request == report["request"], "Final sample plan changed")
    scan = report["decode"]
    check_decode(scan, request["frames"])
    items = schedule(request["frames"], request["windows"], scan)
    folder = state/f"final-check-{token}"
    require(not folder.is_symlink() and set(items) == set(report["items"]), "Missing final checks")
    for key, expected in items.items():
        for ext in ("wav", "jpg"):
            path = folder/(key+"."+ext)
            require(not path.is_symlink() and path.is_file(), "Missing final evidence")
            expected[ext] = digest(path)
        require(expected == report["items"][key], "Changed final evidence: " + key)
    checksum = decision(state, "final", report)
    answers = read(state/f"final-decisions-{token}.json")
    for key, note in answers["items"].items():
        heard = " ".join(note.get("heard", "").split())
        seen = " ".join(note.get("seen", "").split())
        require(len(heard) >= 8 and len(seen) >= 8 and heard != seen,
                key + ": document both the audio and the screen")
    return checksum
