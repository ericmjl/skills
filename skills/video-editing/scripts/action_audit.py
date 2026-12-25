# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Verify spoken action order and subtitle text."""

import re

from english import tokens
from screen_sync import locate, timed_tokens


def require(ok, message):
    if not ok:
        raise ValueError(message)


def contract(plan, results=None):
    if not plan.get("action_review"):
        return
    require(plan.get("screen_sync") is True, "Action review requires a screen scan")
    for i, spec in enumerate(plan["units"]):
        name = f"u{i + 1:04d}"
        rules = spec.get("actions", {})
        if results is not None and "transcript" in results[i]:
            from english import differences

            edits = differences(spec["spoken"], results[i]["transcript"])
            negatives = {"not", "never", "no", "without", "neither", "nor", "nothing", "nobody"}
            require(
                not any(
                    negatives.intersection(edit[field].split())
                    for edit in edits
                    for field in ("expected", "heard")
                ),
                name + ": narration negation changed, check pronunciation and regenerate",
            )
        # Verify the visible objects in script order, independently of any subtitle match.
        for field in ("display", "spoken", "heard"):
            if field == "heard":
                if results is None:
                    continue
                heard = timed_tokens(results[i]["words"])
            else:
                heard = [(t, j, j + 1, 1.0) for j, t in enumerate(tokens(spec[field]))]
            positions = []
            for key in rules.get("sequence", []):
                mark = {"phrase": key} if isinstance(key, str) else key
                try:
                    positions.append(locate(heard, mark))
                except ValueError as exc:
                    raise ValueError(f"{name} {field}: {exc}") from exc
            require(
                all(x < y for x, y in zip(positions, positions[1:])),
                f"{name}: wrong action order in {field}",
            )
            words = [w[0] for w in heard]
            for phrase in rules.get("exclude", []):
                parts = tokens(phrase)
                require(
                    parts and not any(words[j : j + len(parts)] == parts for j in range(len(words))),
                    f"{name}: unexpected {phrase} in {field}",
                )
        if rules:
            require(
                rules.get("sequence") and rules.get("object", "").strip(),
                name + ": describe the object and its cues",
            )
            for key in rules.get("bindings", []):
                require(
                    any(tokens(m["phrase"]) == tokens(key) for m in spec.get("anchors", [])),
                    name + ": missing required motion anchor " + key,
                )


def check_captions(srt, audit):
    from cues import to_ms

    blocks = iter(re.split(r"\n\s*\n", srt.strip()))
    block = next(blocks, None)
    for voice in audit["timeline"]:
        start = round(1000 * voice["english_start"])
        end = round(1000 * voice["english_end"])
        parts = []
        while block:
            unused, span, text = block.split("\n", 2)
            left, right = map(to_ms, span.split(" --> "))
            if left >= end:
                break
            require(start <= left and right <= end, voice["id"] + ": captions cross unit boundary")
            parts.extend(text.split())
            block = next(blocks, None)
        require(
            parts == voice["display"].split(), voice["id"] + ": captions differ from reviewed script"
        )
    require(block is None, "Trailing captions")
