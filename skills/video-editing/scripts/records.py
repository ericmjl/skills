# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Rebuild the local review document from the current per-recording state."""

import hashlib
import html
from collections import Counter

from backend import read
from language import write_text
from timeline import FPS

HEADER = "<!-- video-editing:generated-v1 -->"
END = "<!-- /video-editing:generated-v1 -->"
LABELS = {
    "pending": "Pending",
    "review": "Needs review or recut",
    "ready": "Done",
    "skipped": "Whole segment discarded",
    "provisional": "Awaiting cross-segment review",
    "unchecked": "Awaiting post-cut check",
    "word_review": "Possible clipped word to check",
}


def cell(text):
    return html.escape(" ".join(str(text).split())).replace("|", "&#124;")


def clock(t):
    ms = round(t * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02}.{ms % 1000:03}"


def span(a, b):
    return f"{clock(a)} – {clock(b)}"


def data(path):
    if path.is_symlink():
        raise ValueError("Unexpected report input link")
    return read(path)


def cut_rows(decision, edl):
    rows = []
    for kind, label in [("remove", "Removed"), ("protect", "Protected")]:
        reasons = decision.get(kind + "_reasons", [])
        for i, (a, b) in enumerate(decision.get(kind, [])):
            why = (
                reasons[i]
                if i < len(reasons) and reasons[i]
                else "See segment notes; no separate reason recorded"
            )
            rows.append([a, span(a, b), label, cell(why)])
    if decision.get("skip"):
        rows.append(
            [
                0,
                "Whole segment",
                "Discarded",
                cell(" ".join(decision.get("notes", [])) or "No reason recorded"),
            ]
        )
    if not edl or decision.get("skip"):
        return rows, []
    gaps = []
    cursor = 0
    total = edl.get("source_frames")
    clips = list(edl["clips"])
    if total is not None:
        clips.append({"f0": total, "f1": total})
    for c in clips:
        a, b = cursor, c["f0"]
        cursor = c["f1"]
        for x, y in sorted(decision.get("remove", [])):
            x, y = round(x * FPS), round(y * FPS)
            if x >= b:
                break
            if y <= a:
                continue
            if x > a:
                gaps.append((a / FPS, x / FPS))
            a = max(a, y)
        if b > a:
            gaps.append((a / FPS, b / FPS))
    return sorted(rows), gaps


def checksum(body):
    return "<!-- sha256 " + hashlib.sha256(body.encode()).hexdigest() + " -->"


def update(session):
    target = session.rough / "edit_record.md"
    if target.is_symlink():
        raise ValueError("Unexpected link for edit_record.md")
    prefix, suffix = "", "\n"
    if target.exists():
        old = target.read_text()
        if old.count(HEADER) != 1 or old.count(END) != 1:
            raise ValueError("Preserving existing untracked edit_record.md")
        prefix, section = old.split(HEADER)
        block, suffix = section.split(END)
        signature, unused, body = block.lstrip("\n").partition("\n")
        if signature != checksum(body):
            raise ValueError("Manual changes in generated section. Move notes below the end marker.")
    sources = session.sources()
    states = [(p, session.stage(p)) for p in sources]
    summary = Counter(s for p, s in states)
    lines = [
        "# Edit record",
        "",
        "All times are relative to each original recording. The list updates as work progresses. Put personal notes on a new line after the end marker at the bottom.",
        "",
        " · ".join(f"{label} {summary[key]}" for key, label in LABELS.items()),
        "",
        "| Original file | Status | Original length | Rough-cut length | Silence removed automatically |",
        "| --- | --- | --- | --- | --- |",
    ]
    detail = []
    for p, state in states:
        d, unused, unused = session.paths(p)
        decision = data(d / "decisions.json") if state != "pending" else {}
        edl = (
            data(d / "edl.json")
            if state in ("ready", "provisional", "skipped", "unchecked", "word_review")
            else None
        )
        rows, gaps = cut_rows(decision, edl)
        length = clock(edl["source_frames"] / FPS) if edl and "source_frames" in edl else "—"
        duration = clock(edl["frames"] / FPS) if edl else "—"
        silence = (
            f"{len(gaps)} spans, {sum(b - a for a, b in gaps):.2f} s"
            if edl and not decision.get("skip")
            else "—"
        )
        if edl and edl.get("clips") and "source_frames" not in edl:
            silence += " (older record does not count the tail)"
        lines.append(f"| {cell(p.name)} | {LABELS[state]} | {length} | {duration} | {silence} |")
        if state == "pending":
            continue
        detail.extend(["", f"## {cell(p.name)} · {LABELS[state]}", ""])
        if state == "review":
            detail.extend(
                ["These decisions are awaiting confirmation; the output has not been verified.", ""]
            )
        if rows:
            detail.extend(
                ["| Position in original | Action | Content and reason |", "| --- | --- | --- |"]
            )
            detail.extend(f"| {t} | {kind} | {why} |" for unused, t, kind, why in rows)
            detail.append("")
        for note in decision.get("notes", []):
            detail.append("- " + cell(note))
        if edl:
            terms = sorted(set(t["term"] for t in edl.get("term_hits", [])))
            if terms:
                detail.append(
                    "- Matched terms (explicitly removed ranges take precedence): "
                    + cell(", ".join(terms))
                )
            detail.extend("- Cut warning: " + cell(w) for w in edl.get("warnings", []))
        if state in ("ready", "provisional", "word_review") and not decision.get("skip"):
            report = data(d / "word_check.json")
            reviewed = session.state(p).get("word_review", {}).get("reasons", [])
            detail.append(
                f"- Post-cut check: {report['edges']} cut edges, {report['checked']} recognition results, "
                f"{len(report['issues'])} to check, {len(reviewed)} reviewed"
            )
            for guard in report.get("guards", []):
                detail.append(
                    f"- Word boundary protected: {cell(guard['word'])} "
                    + span(guard["start"], guard["end"])
                )
            if "retry" in report:
                decision_text = (
                    "Local adjustment applied"
                    if report["retry"]["accepted"]
                    else "No improvement; original cut kept"
                )
                detail.append("- Local trial cut: " + decision_text)
            for i, item in enumerate(report["issues"]):
                result = cell(reviewed[i]) if i < len(reviewed) else "To check"
                detail.append(
                    f"- {cell(item['word'])}, original {span(*item['source'])}"
                    f", rough cut {clock(item['at'])}: {result}"
                )
        if gaps:
            detail.extend(
                [
                    "",
                    "<details><summary>Original ranges where silence was removed automatically</summary>",
                    "",
                ]
            )
            detail.extend("- " + span(a, b) for a, b in gaps)
            detail.extend(["", "</details>", ""])
    body = "\n".join(lines + detail).rstrip() + "\n"
    write_text(target, prefix + HEADER + "\n" + checksum(body) + "\n" + body + END + suffix)
