# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Compare delivered dubs of one source locally. No remote jobs or media processing."""
import argparse
from bisect import bisect_right
from html import escape
import json
from pathlib import Path
import re
from urllib.parse import quote

from dub import child, require, source
import screen_sync as sync
from spark import HERE, atomic, digest, read, save


def load_run(folder, reference):
    audit = read(child(folder, "review.json"))
    receipt = read(child(folder, "delivered.json"))
    require(receipt["token"] == audit["token"], "Review and delivery differ")
    report = read(child(folder, receipt["report"]))
    final = child(folder.parent.parent, "final")
    for ext in ("mp4", "srt"):
        path = child(final, folder.name + "." + ext)
        require(path.is_file() and digest(path) == receipt["hashes"][ext], "Changed output: " + ext)
    captions = sync.captions(child(final, folder.name + ".srt"))
    timeline = audit["timeline"]
    starts = [u["source_start"] for u in timeline] + [report["source_duration"]]
    require(starts[0] == 0 and report["frames"] == sum(u["frames"] for u in timeline),
            "Expected a full delivery")
    rows, metrics = [], {}
    for i, row in enumerate(timeline):
        a, b = starts[i:i+2]
        require(a < b and re.fullmatch(r"takes/[a-f0-9]{64}\.wav", row["audio"]), "Invalid timeline")
        take = child(child(folder, "takes"), Path(row["audio"]).stem + ".json")
        require(digest(take) == read(child(take.parent, take.stem + ".ok"))["result"], "Changed ASR")
        result = read(take)
        require(result["samples"] == row["samples"], "Wrong take length")
        heard = sync.timed_tokens(result["words"])
        knots = row.get("knots", [[a, 0], [b, row["frames"]]])
        require(abs(knots[-1][0]-b) < .03 and knots[-1][1] == row["frames"] and
                knots[0] == [a, 0] and all(x < y and m < n for (x,m),(y,n) in zip(knots, knots[1:])),
                "Invalid screen clock")
        rows.append((row, heard, knots))
        ref = [v for v in reference if a-.001 <= v[1] and v[2] <= b+.001]
        for hit in sync.candidates(ref, row, heard):
            key = (a, b, hit["cue"], hit["phrase"])
            metrics[key] = sync.gap(hit, knots)
    return dict(rows=rows, starts=starts, captions=captions, metrics=metrics,
                name=folder.name, path="../../final/" + quote(folder.name, safe="") + ".mp4")


def clip(run, point, phrase):
    starts = run["starts"]
    i = bisect_right(starts, point)-1
    require(0 <= i < len(run["rows"]), "Example outside source")
    row, heard, knots = run["rows"][i]
    origin = row["english_start"]
    mark = {"phrase": phrase} if isinstance(phrase, str) else phrase
    voice = [round(origin + sync.locate(heard, dict(mark, edge=k)), 3) for k in ("start", "end")]
    require(origin <= voice[0] < voice[1] <= row["english_end"]+.05, "Review phrase time")
    return dict(a=origin, b=row["english_end"], at=origin+sync.interpolate(knots, point),
                word=mark["phrase"], voice=voice,
                knots=[[x, round(origin+y/60, 6)] for x,y in knots],
                cues=[[a,b,t.strip()] for _,a,b,t in run["captions"]
                      if origin-.03 <= a < row["english_end"]-.03])


def compare(old, new, config):
    items = []
    for spec in config["examples"]:
        point = spec["at"]
        pair = [clip(run, point, spec[key]) for run,key in ((old,"old"),(new,"new"))]
        # Frame-preserving switches require both excerpts to cover the same source.
        require(all(abs(pair[0]["knots"][k][0] - pair[1]["knots"][k][0]) < .03 for k in (0,-1)),
                "Use examples with the same source boundaries")
        items.append(dict(title=spec["title"], note=spec["note"], src=point, v=pair))
    require(items, "Choose at least one verified action")
    data = json.dumps(dict(items=items, paths=[old["path"],new["path"]]),
                      ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    template = (HERE.parent/"references"/"compare.html").read_text(encoding="utf-8")
    head, tail = template.split("COMPARISON_JSON")
    page = head.replace("EPISODE_NAME", escape(config["title"])) + data + tail
    common = sorted(old["metrics"].keys() & new["metrics"].keys())
    pairs = [dict(start=k[0], stop=k[1], cue=k[2], phrase=k[3],
                  before=old["metrics"][k], after=new["metrics"][k]) for k in common]
    def counts(key):
        return {str(t):sum(abs(p[key]) > t for p in pairs) for t in (.5, 1, 1.5, 2)}
    report = dict(runs=[old["name"], new["name"]], paired=len(pairs),
                  candidates=[len(old["metrics"]), len(new["metrics"])],
                  outside_seconds=dict(before=counts("before"), after=counts("after")),
                  reference_windows=pairs)
    return page, report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("run")
    cli.add_argument("--from-run", required=True)
    args = cli.parse_args()
    data = child(child(Path.cwd(), "english"), "_data")
    old, new = (child(data, name) for name in (args.from_run, args.run))
    left, right = (read(child(d, "source.json")) for d in (old, new))
    require(old != new and left["stop"] is None and right["stop"] is None and
            left["signature"]["sha256"] == right["signature"]["sha256"], "Different source or preview")
    src = source(Path.cwd(), right["source"])
    require(digest(src) == right["signature"]["sha256"], "Source changed")
    ref = sync.references(src)
    page, report = compare(load_run(old, ref), load_run(new, ref),
                           read(child(new, "examples.json")))
    atomic(child(new, "compare.html"), page)
    save(child(new, "paired-windows.json"), report)
    print("Diagnostic reference windows:", report["paired"], report["outside_seconds"])
    print("Local comparison:", new/"compare.html")


if __name__ == "__main__":
    main()
