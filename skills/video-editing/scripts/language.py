# /// script
# requires-python = ">=3.10"
# dependencies = ["pypdf", "opencc-python-reimplemented"]
# ///
"""Project terminology and clock-locked localization."""

import hashlib
import json
import os
import re
import uuid
from collections import Counter
from pathlib import Path


def paper_pages(filename):
    path = Path(filename)
    if (
        path.is_symlink()
        or any(p.casefold().startswith(".env") for p in (*path.parts, *path.resolve().parts))
        or path.suffix.lower() not in (".txt", ".md", ".pdf")
        or not path.is_file()
    ):
        raise ValueError("Use an ordinary paper PDF, TXT or Markdown file")
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader

        return [p.extract_text() or "" for p in PdfReader(str(path)).pages]
    return [path.read_text(encoding="utf-8-sig")]


def candidates(paths):
    if not paths:
        raise ValueError("Supply --paper for each source")
    result = []
    pattern = re.compile(r"(?<![A-Za-z0-9])[A-Za-z][A-Za-z0-9]*(?:[+./_-][A-Za-z0-9]+)*(?![A-Za-z0-9])")
    for path in paths:
        pages = paper_pages(path)
        text = "\n".join(pages)
        if not text.strip():
            raise ValueError("Paper has no selectable text. Use a verified abstract instead.")
        tokens = pattern.findall(text)
        count = Counter(
            t
            for t in tokens
            if 2 <= len(t) <= 48 and (any(c.isupper() or c.isdigit() for c in t[1:]) or "-" in t)
        )
        entries = []
        for word, n in count.most_common(100):
            i = next(i for i, p in enumerate(pages) if word in p)
            start = pages[i].find(word)
            excerpt = pages[i][max(0, start - 55) : start + len(word) + 55]
            entries.append(dict(term=word, count=n, page=i + 1, context=" ".join(excerpt.split())))
        result.append(
            dict(
                source=path.name,
                sha256=hashlib.sha256(text.encode()).hexdigest(),
                introduction=text[:4500],
                candidates=entries,
            )
        )
    return result


def glossary(path):
    if path.is_symlink():
        raise ValueError("Refusing a linked glossary")
    if not path.exists():
        return []
    items = json.loads(path.read_text())["terms"]
    if not isinstance(items, list):
        raise ValueError("Expected a list of approved terms")
    seen = set()
    for entry in items:
        term = entry["term"]
        aliases = entry.get("aliases", [])
        if not isinstance(aliases, list) or not str(entry.get("source", "")).strip():
            raise ValueError("Check term sources and aliases")
        for name in [term, *aliases]:
            if (
                not isinstance(name, str)
                or not 1 <= len(name.strip()) <= 96
                or not name.isprintable()
                or not name.strip() == name
            ):
                raise ValueError("Invalid term or alias")
        if term.casefold() in seen:
            raise ValueError("Duplicate term: " + term)
        seen.add(term.casefold())
    return items


def prompt(user, terms):
    extra = []
    for t in terms:
        word = t["term"]
        if len(", ".join(extra + [word])) <= 300:
            extra.append(word)
    return " ".join(x for x in (user.strip(), ", ".join(extra)) if x)


def matches(terms, transcript_b, transcript_a):
    """Protect detected whole terms, including multi-token aliases, on either ASR clock."""
    if not terms:
        return []
    mapping = {}
    for t in terms:
        for n in [t["term"], *t.get("aliases", [])]:
            key = re.sub(r"\s+", "", n).casefold()
            if key in mapping and mapping[key] != t["term"]:
                raise ValueError("Ambiguous glossary alias: " + n)
            mapping[key] = t["term"]
    found = []
    for model, words, field in [
        ("transcript_b", transcript_b["words"], "text"),
        ("transcript_a", [w for s in transcript_a for w in s.get("words", [])], "word"),
    ]:
        tokens = [
            (re.sub(r"\s+", "", w[field]).casefold().strip('，。！？,!?;:、()（）"“”.；：…‘’[]【】'), w)
            for w in words
        ]
        tokens = [(k, w) for k, w in tokens if k]
        for i, (unused, first) in enumerate(tokens):
            key = ""
            for j in range(i, min(len(tokens), i + 24)):
                part, last = tokens[j]
                if j > i and last["start"] - tokens[j - 1][1]["end"] > 0.35:
                    break
                key += part
                if len(key) > 96:
                    break
                if key in mapping and 0 < last["end"] - first["start"] <= 5:
                    found.append(
                        dict(term=mapping[key], model=model, start=first["start"], end=last["end"])
                    )
    return found


def parse_srt(path, duration):
    if path.is_symlink():
        raise ValueError("Unexpected SRT link")
    rows = re.split(r"\n[ \t]*\n", path.read_text(encoding="utf-8-sig").strip())
    prev = 0
    result = []

    def ms(ts):
        if not re.fullmatch(r"\d{2,}:[0-5]\d:[0-5]\d,\d{3}", ts):
            raise ValueError("Invalid SRT timestamp")
        a, b, c, d = map(int, re.split("[:,]", ts))
        return ((a * 60 + b) * 60 + c) * 1000 + d

    for i, row in enumerate(rows, 1):
        line = row.splitlines()
        if len(line) < 3 or line[0] != str(i) or not "".join(line[2:]).strip():
            raise ValueError("Empty or misnumbered cue " + str(i))
        a, b = map(ms, line[1].split(" --> "))
        if not prev <= a < b <= round(duration * 1000):
            raise ValueError("Invalid timing at cue " + str(i))
        result.append(dict(id=i, clock=line[1], source="\n".join(line[2:])))
        prev = b
    return result


def draft(rows):
    from opencc import OpenCC

    from llm import translations

    simp, trad = OpenCC("t2s"), OpenCC("s2t")
    cues = []
    for row in rows:
        text = row["source"]
        chinese = bool(re.search("[一-鿿]", text))
        cues.append(
            dict(
                row,
                zh=simp.convert(text) if chinese else "",
                hant=trad.convert(text) if chinese else "",
                en="" if chinese else text,
            )
        )
    translations(cues)
    return dict(reviewed=False, cues=cues)


def localized(rows, data):
    items = data["cues"]
    if data.get("reviewed") is not True or len(items) != len(rows):
        raise ValueError("Incomplete or unreviewed translations")
    from opencc import OpenCC

    converter = OpenCC("s2t")
    texts = {"zh": [], "hant": [], "en": []}
    for row, item in zip(rows, items):
        if any(item.get(k) != v for k, v in row.items()):
            raise ValueError("Stale or reordered translation at cue " + str(row["id"]))
        if item["hant"] == item["zh"] and converter.convert(item["zh"]) != item["zh"]:
            raise ValueError("Unconverted Traditional Chinese")
        for lang in texts:
            t = item[lang]
            if (
                not isinstance(t, str)
                or not t.strip()
                or "\r" in t
                or "-->" in t
                or any(not line.strip() for line in t.splitlines())
                or t.strip().casefold() in ("todo", "tbd", "...", "[translation failed]")
            ):
                raise ValueError("Missing or invalid " + lang + " at cue " + str(row["id"]))
            if (
                lang in ("zh", "hant")
                and re.search("[a-zA-Z]{2,} +[a-zA-Z]{2,}", row["source"])
                and t.strip() == row["source"].strip()
                and not re.search("[一-鿿]", t)
            ):
                raise ValueError("Check untranslated Chinese at cue " + str(row["id"]))
            if (
                lang == "en"
                and re.search(r"[一-鿿]", t)
                and (
                    t.strip() in (item["zh"].strip(), item["hant"].strip())
                    or not re.search(r"[A-Za-z]", t)
                )
            ):
                raise ValueError("Untranslated English at cue " + str(row["id"]))
            texts[lang].append(f"{row['id']}\n{row['clock']}\n{t.strip()}\n\n")
    return {key: "".join(values) for key, values in texts.items()}


def write_text(path, text):
    if path.is_symlink():
        raise ValueError("Unexpected link: " + path.name)
    tmp = path.with_name(".tmp-" + uuid.uuid4().hex)
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
