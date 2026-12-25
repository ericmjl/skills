# /// script
# requires-python = ">=3.10"
# dependencies = ["pypdf", "opencc-python-reimplemented"]
# ///
"""Project terminology and clock-locked localization. Text never goes to a translation API."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid


def local_text(mode, text):
    # Reuse the interpreter that runs this script, so dependencies installed by `uv run` are available.
    cmd = [sys.executable, "-IB", __file__, mode]
    output = subprocess.run(cmd, input=json.dumps(text), capture_output=True, text=True)
    if output.returncode:
        raise RuntimeError("Local text processing failed: " + output.stderr[-900:])
    return json.loads(output.stdout)


def paper_pages(filename):
    path = Path(filename)
    if (path.is_symlink() or any(p.casefold().startswith(".env") for p in (*path.parts, *path.resolve().parts))
            or path.suffix.lower() not in (".txt", ".md", ".pdf") or not path.is_file()):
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
        pages = local_text("paper", str(path))
        text = "\n".join(pages)
        if not text.strip():
            raise ValueError("Paper has no selectable text. Use a verified abstract instead.")
        tokens = pattern.findall(text)
        count = Counter(t for t in tokens if 2 <= len(t) <= 48 and
                        (any(c.isupper() or c.isdigit() for c in t[1:]) or "-" in t))
        entries = []
        for word, n in count.most_common(100):
            i = next(i for i, p in enumerate(pages) if word in p)
            start = pages[i].find(word)
            excerpt = pages[i][max(0, start-55):start+len(word)+55]
            entries.append(dict(term=word, count=n, page=i+1, context=" ".join(excerpt.split())))
        result.append(dict(source=path.name, sha256=hashlib.sha256(text.encode()).hexdigest(),
                           introduction=text[:4500], candidates=entries))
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
            if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 96
                    or not name.isprintable() or not name.strip() == name):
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


def matches(terms, qwen, whisper):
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
    for model, words, field in [("qwen", qwen["words"], "text"),
                                ("whisper", [w for s in whisper for w in s.get("words", [])], "word")]:
        tokens = [(re.sub(r"\s+", "", w[field]).casefold().strip("，。！？,!?;:、()（）\"“”.；：…‘’[]【】"), w)
                  for w in words]
        tokens = [(k, w) for k, w in tokens if k]
        for i, (_, first) in enumerate(tokens):
            key = ""
            for j in range(i, min(len(tokens), i+24)):
                part, last = tokens[j]
                if j > i and last["start"] - tokens[j-1][1]["end"] > .35:
                    break
                key += part
                if len(key) > 96:
                    break
                if key in mapping and 0 < last["end"]-first["start"] <= 5:
                    found.append(dict(term=mapping[key], model=model,
                                      start=first["start"], end=last["end"]))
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
        a,b,c,d = map(int, re.split("[:,]", ts))
        return ((a*60+b)*60+c)*1000+d
    for i, row in enumerate(rows, 1):
        line = row.splitlines()
        if len(line)<3 or line[0]!=str(i) or not "".join(line[2:]).strip():
            raise ValueError("Empty or misnumbered cue " + str(i))
        a,b = map(ms, line[1].split(" --> "))
        if not prev <= a < b <= round(duration*1000):
            raise ValueError("Invalid timing at cue " + str(i))
        result.append(dict(id=i, clock=line[1], zh="\n".join(line[2:])))
        prev = b
    return result


def draft(rows):
    strings = local_text("traditional", [r["zh"] for r in rows])
    if len(strings) != len(rows):
        raise ValueError("Incomplete Traditional Chinese draft")
    return dict(reviewed=False, cues=[dict(r, hant=t, en="") for r,t in zip(rows,strings)])


def localized(rows, data):
    items = data["cues"]
    if data.get("reviewed") is not True or len(items) != len(rows):
        raise ValueError("Incomplete or unreviewed translations")
    texts = {"hant": [], "en": []}
    identical = [row for row,item in zip(rows,items)
                 if row["zh"] == item.get("hant") and re.search(r"[一-鿿]",row["zh"])]
    if identical:
        expected = local_text("traditional",[r["zh"] for r in identical])
        for r,converted in zip(identical,expected):
            if converted != r["zh"]:
                raise ValueError("Simplified text copied to Traditional at cue " + str(r["id"]))
    for row, item in zip(rows, items):
        if any(item.get(k) != v for k,v in row.items()):
            raise ValueError("Stale or reordered translation at cue " + str(row["id"]))
        for lang in texts:
            t = item[lang]
            if (not isinstance(t, str) or not t.strip() or "\r" in t or "-->" in t
                    or any(not line.strip() for line in t.splitlines())
                    or t.strip().casefold() in ("todo","tbd","...","[translation failed]")):
                raise ValueError("Missing or invalid " + lang + " at cue " + str(row["id"]))
            if lang == "en" and re.search(r"[一-鿿]",t) and (
                    t.strip() in (row["zh"].strip(), item["hant"].strip())
                    or not re.search(r"[A-Za-z]",t)):
                raise ValueError("Untranslated English at cue " + str(row["id"]))
            texts[lang].append(f"{row['id']}\n{row['clock']}\n{t.strip()}\n\n")
    return {key:"".join(values) for key,values in texts.items()}


def write_text(path, text):
    if path.is_symlink():
        raise ValueError("Unexpected link: " + path.name)
    tmp = path.with_name(".tmp-" + uuid.uuid4().hex)
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


if __name__ == "__main__":
    value = json.load(sys.stdin)
    if sys.argv[1] == "traditional":
        from opencc import OpenCC
        converter = OpenCC("s2t")
        print(json.dumps([converter.convert(t) for t in value]))
    elif sys.argv[1] == "paper":
        print(json.dumps(paper_pages(value)))
    else:
        raise ValueError("Unknown local text operation")
