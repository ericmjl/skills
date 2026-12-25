"""Align visual events to recognized narration on a 60 fps timeline."""
import bisect
from collections import defaultdict
import math
from pathlib import Path
import re
import statistics

from cues import to_ms
from english import tokens
from spark import HERE, Job, digest, read, save

FPS = 60


def events(data):
    # Large changes and scrolling use the same review path. Do not count each frame as a turn.
    pages, ink, cursor = [], [], []
    for t, changed, net, held, x0, y0, x1, y1 in data["rows"]:
        if changed >= 8500:
            pages.append((t, changed, x0, y0, x1, y1))
        elif held >= 5 and net >= 2 and changed < 1200:
            ink.append((t, held, x0, y0, x1, y1))
        elif 9 <= changed <= 350 and 0 < x1-x0 <= 155 and 0 < y1-y0 <= 130:
            cursor.append((t, changed, x0, y0, x1, y1))

    def group(kind, points, gap, threshold):
        items = []
        for point in points:
            if not items or point[0] - items[-1][-1][0] > gap:
                items.append([])
            items[-1].append(point)
        for group in items:
            weight = sum(p[1] for p in group)
            if weight < threshold or (kind == "pointer" and len(group) < 3):
                continue
            if kind != "page" and any(group[0][0]-.4 <= p[0] <= group[-1][0]+.4 for p in pages):
                continue
            box = [f(p[k] for p in group) for f, k in ((min,2),(min,3),(max,4),(max,5))]
            yield dict(kind=kind, at=group[0][0], end=group[-1][0], box=box,
                       signal=weight, samples=len(group))

    return sorted([*group("page", pages, .61, 8500), *group("ink", ink, .81, 15),
                   *group("pointer", cursor, .41, 60)], key=lambda e: e["at"])


def scan(state, src, info):
    request = dict(first=info["first"], stop=info["stop"], source_hash=info["signature"]["sha256"])
    save(state/"scan-request.json", request)
    with Job(state) as job:
        job.room(src.stat().st_size + 2_000_000_000)
        job.put(src, "source.mp4")
        job.put(HERE/"screen.py", "screen.py")
        job.put(state/"scan-request.json", "scan-request.json")
        job.shell("ulimit -c 0 && python3 -IB screen.py source")
        for name in ("screen.json", "overview.jpg"):
            job.get(name, state/name)
    data = read(state/"screen.json")
    if digest(src) != data["source_hash"]:
        raise ValueError("Source changed while scanning")
    detected = events(data)
    save(state/"events.json", detected)
    print("Review visual events:", len(detected), state/"events.json")


def captions(file):
    if file.is_symlink():
        raise ValueError("Linked caption file")
    rows = []
    for block in re.split(r"\n\s*\n", file.read_text(encoding="utf-8-sig").strip()):
        n, times, text = block.split("\n", 2)
        a, b = (to_ms(s)/1000 for s in times.split(" --> "))
        if int(n) != len(rows)+1 or b <= a or (rows and a < rows[-1][2]):
            raise ValueError("Invalid reference timing")
        rows.append((int(n), a, b, text))
    return rows


def references(src):
    zh, en = src.with_suffix(".srt"), src.with_suffix(".en.srt")
    if not (zh.is_file() and en.is_file()):
        return []
    a, b = captions(zh), captions(en)
    if [r[:3] for r in a] != [r[:3] for r in b]:
        raise ValueError("English reference is on a different source clock")
    return b


def locate(heard, mark):
    phrase = tokens(mark["phrase"])
    if not phrase:
        raise ValueError("Empty anchor phrase")
    parts = [p[0] for p in heard]
    found = [i for i in range(len(parts)-len(phrase)+1) if parts[i:i+len(phrase)] == phrase]
    occ = mark.get("occurrence", 1)
    if (not isinstance(occ, int) or not 1 <= occ <= len(found)
            or len(found) > 1 and "occurrence" not in mark):
        raise ValueError("Missing or ambiguous spoken anchor: " + mark["phrase"])
    j = found[occ-1]
    a, b = heard[j][1], heard[j+len(phrase)-1][2]
    return {"start":a, "mid":(a+b)/2, "end":b}[mark.get("edge","mid")]


def interpolate(knots, t):
    for (a, x), (b, y) in zip(knots, knots[1:]):
        if t <= b:
            return (x + (y-x)*max(0, (t-a)/(b-a)))/FPS
    return knots[-1][1]/FPS


WEAK = set("""a the an you our my we they his their in of on from to as so at there this that
and do is does these what who when where have can about be just like think get for it if are
with will take one some us more by go how into than your look see time two not here now i has
out each all those because up would which been other did say was only or me then""".split())


def phrases(seq):
    positions = defaultdict(list)
    for j in range(len(seq)):
        for k in range(j+2, min(j+6, len(seq))+1):
            if seq[j][1] != seq[k-1][1]:
                break
            p = tuple(w[0] for w in seq[j:k])
            if not all(w in WEAK for w in p):
                positions[p].append((j,k))
    return positions


def candidates(ref, unit, heard):
    a = [(t,n,start,end) for n,start,end,text in ref for t in tokens(text)]
    b = [(t,0) for t in tokens(unit["display"])]
    c = [(w[0],0) for w in heard]
    original, written, spoken = map(phrases, (a,b,c))
    used, taken = set(), set()
    for p in sorted(original, key=lambda k: -len(k)):
        if not len(original[p]) == len(written[p]) == len(spoken[p]) == 1:
            continue
        l,r = original[p][0]
        x,y = spoken[p][0]
        if used.intersection(range(l,r)) or taken.intersection(range(x,y)):
            continue
        if min(w[3] for w in heard[x:y]) < .75:
            continue
        used.update(range(l,r))
        taken.update(range(x,y))
        yield dict(cue=a[l][1], source=[a[l][2],a[l][3]], phrase=" ".join(p),
                   voice=[heard[x][1],heard[y-1][2]])


def gap(hit, knots):
    middle = statistics.mean(hit["voice"])
    a,b = [interpolate(knots,t) for t in hit["source"]]
    return round(middle-min(b,max(a,middle)), 3)


def simplify_events(detected):
    return {k:sum(e["kind"]==k for e in detected) for k in ("page","ink","pointer")}


def timed_tokens(words):
    # Whisper can split a decimal into "16" and ".5". The latter is not another number.
    out = []
    previous = ""
    for index,word in enumerate(words):
        text = word["word"].strip()
        # Handle a thousands group split into a second token such as "60", ",000".
        if re.fullmatch(r"\d{1,3}",text) and index+1<len(words):
            k = index+1
            while k<len(words) and re.fullmatch(r",\d{3}[.!?]?",words[k]["word"].strip()):
                text += words[k]["word"].strip()
                k += 1
            if k>index+1:
                word = dict(word,end=words[k-1]["end"])
        if previous and re.fullmatch(r",\d{3}[.!?]?", text) and re.search(r",\d{3}",previous):
            continue
        parts = tokens(text)
        if (previous[-1:].isdigit() and re.match(r"^\.\d", text)
                and parts[:2]==["zero","point"]):
            parts = parts[1:]
        out.extend((t,word["start"],word["end"],word.get("probability",0)) for t in parts)
        if text:
            previous = text
    return out


def retime(unit, result, spec, end, detected, ref):
    start = unit["start"]
    heard = timed_tokens(result["words"])
    base = (result["samples"]+399)//400
    baseline = [(start,0),(end,base)]
    hits = list(candidates(ref, unit, heard))
    for h in hits:
        h["before"] = gap(h, baseline)
    conflict = any(a["cue"] < b["cue"] and a["voice"][0] > b["voice"][0] for a in hits for b in hits)
    flags = []
    if conflict:
        flags.append("phrase_order")
    if not hits and detected:
        flags.append("no_reference_match")
    limit = float(spec.get("max_speed",1.25))
    if not 1 <= limit <= 2.0:
        raise ValueError("Invalid writing speed limit")
    pad = float(spec.get("hold",0))
    if not 0 <= pad <= 6:
        raise ValueError("Review end hold")
    total = base + math.ceil(FPS*pad-1e-9)
    marks = []
    # Explicit anchors use actual recognized speech. Reject reversals instead of reordering pictures.
    for mark in spec.get("anchors",[]):
        at = float(mark["at"])
        target = round(FPS * (locate(heard,mark) - float(mark.get("lead",0))))
        previous = (marks[-1]["at"],marks[-1]["frame"]) if marks else (start,0)
        if not (previous[0]+.05 <= at < end-.05 and previous[1]+3 <= target < total):
            raise ValueError("Anchor order or boundary conflict: " + unit["id"] + " " + mark["phrase"])
        prior = marks[-1] if marks else {}
        if prior.get("protect") and target-previous[1] < (at-previous[0])*FPS/limit-.5:
            raise ValueError("Writing too fast between anchors: " + unit["id"])
        marks.append(dict(at=at, frame=target, phrase=mark["phrase"], kind=mark.get("kind","ink"),
                          protect=bool(mark.get("protect")), lead=mark.get("lead",0), method="explicit"))
    if marks and marks[-1]["protect"]:
        m = marks[-1]
        total = max(total, m["frame"] + math.ceil((end-m["at"])*FPS/limit-1e-6))
    if total > base+6*FPS:
        raise ValueError("Rewrite the narration to leave time for writing: " + unit["id"])
    knots = [(start,0)] + [(m["at"],m["frame"]) for m in marks] + [(end,total)]
    # Apply small, local corrections only where a visible event corroborates a unique phrase.
    # Explicitly timed units are not warped a second time.
    if not marks and not conflict and spec.get("auto",True):
        for h in sorted(hits, key=lambda h: -abs(h["before"])):
            if not .24 < abs(h["before"]) <= 2.7 or len(marks)>=3:
                continue
            a,b = h["source"]
            near = [e for e in detected if a-.12 <= e["at"] <= b+.12
                    and (e["kind"]=="page" or (e["kind"]=="ink" and e["signal"]>=35
                    and not (e["box"][0]>540 and e["box"][1]>295)))]
            if not near:
                continue
            event = min(near, key=lambda e: abs(e["at"]-(a+b)/2))
            at = event["at"]
            if min(abs(at-x) for x,y in knots)<.65:
                continue
            pos = bisect.bisect_left([x for x,y in knots],at)
            x0,y0 = knots[pos-1]
            x1,y1 = knots[pos]
            ratio = (y1-y0)/(x1-x0)
            low = max(y0+(at-x0)*max(32,ratio*.70),y1-(x1-at)*min(110,ratio*1.50))
            high = min(y0+(at-x0)*min(110,ratio*1.50),y1-(x1-at)*max(32,ratio*.70))
            if high <= low:
                continue
            current = interpolate(knots,at)*FPS
            aim = statistics.mean(h["voice"])*FPS
            step = min(72,max(-72,aim-current))
            target = round(min(high,max(low,current+step)))
            if abs(target-current) < 6:
                continue
            proposed = knots[:pos]+[(at,target)]+knots[pos:]
            if abs(gap(h,proposed)) >= abs(gap(h,knots))-.08:
                continue
            if any(abs(gap(r,proposed)) > abs(gap(r,knots))+.12 for r in hits):
                continue
            marks.append(dict(at=at, frame=target, phrase=h["phrase"], kind=event["kind"],
                              method="visual_phrase",protect=False,lead=0))
            knots = proposed
    if any(not any(e["kind"]==m["kind"] and abs(e["at"]-m["at"])<=.41 for e in detected)
           for m in marks if m["method"]=="explicit"):
        flags.append("inspect_source_frame")
    for h in hits:
        h["after"] = gap(h,knots)
    if any(abs(h["after"])>1 for h in hits):
        flags.append("phrase_window")
    for x,y in zip(knots,knots[1:]):
        speed = (y[0]-x[0])*FPS/(y[1]-x[1])
        if speed>2.05 or speed<.45:
            flags.append("speed")
    return dict(frames=total, hold_frames=total-base, knots=[list(k) for k in knots], anchors=sorted(marks,key=lambda m:m["at"]),
                flags=sorted(set(flags)), events=detected, matches=hits)


def build(state, src, info, plan, units, results):
    data = read(state/"screen.json")
    stop = info["stop"] if info["stop"] is not None else data["duration"]
    if (data["source_hash"] != info["signature"]["sha256"] or data["first"]!=info["first"]
        or abs(data["stop"]-stop)>.03 or data["version"] != 1
        or abs((len(data["rows"])+1)/data["rate"] - (stop-data["first"]))>.35):
        raise ValueError("Run scan for this source and range")
    detected = events(data)
    refs = references(src)
    rows = []
    for i, (unit,take,settings) in enumerate(zip(units,results,plan["units"],strict=True)):
        end = units[i+1]["start"] if i+1 < len(units) else stop
        start = unit["start"]
        relevant = [e for e in detected if start<=e["at"]<end]
        ref = [r for r in refs if start-.001<=r[1] and r[2]<=end+.001]
        rows.append(retime(unit, take, settings, end, relevant, ref))
    return dict(version=1,source_hash=data["source_hash"], detector=simplify_events(detected),
                rate=data["rate"], source_stop=stop, units=rows)


def compare(sync, observed, source=None):
    measured = events(observed)
    targets, offset = [], 0
    unchecked = []
    for i,row in enumerate(sync["units"],1):
        for m in row["anchors"]:
            if m["method"]!="explicit":
                continue
            if m["kind"]=="pointer" or not any(e["kind"]==m["kind"] and
                    abs(m["at"]-e["at"])<=.41 for e in row["events"]):
                unchecked.append(dict(id=f"u{i:04d}",src=m["at"],at=(offset+m["frame"])/FPS,
                                      label=m["phrase"],status="inspect_source_frame"))
        for e in row["events"]:
            if e["kind"]=="pointer":
                continue
            explicit = [m for m in row["anchors"] if m["kind"]==e["kind"] and abs(m["at"]-e["at"])<.41]
            targets.append(dict(kind=e["kind"],src=e["at"],box=e["box"],weight=e["signal"],
                 at=round(offset/FPS+interpolate(row["knots"],e["at"]),3),
                 label=explicit[0]["phrase"] if explicit else None))
        offset += row["frames"]
    if abs(offset/FPS-observed["duration"])>.035:
        raise ValueError("Output observation and assembly length differ")
    # A speed change can merge or split pen strokes. Match the first localized
    # additions in the source to individual persistent changes in the decoded output.
    if source is not None:
        if source["source_hash"] != sync["source_hash"]:
            raise ValueError("Unknown source for event comparison")
        samples = {r[0]:r for r in source["rows"]}
        measured = [m for m in measured if m["kind"]=="page"]
        measured += [dict(kind="ink",at=t,signal=n,box=[x0,y0,x1,y1])
                     for t,delta,net,n,x0,y0,x1,y1 in observed["rows"]
                     if n>=4 and delta<1200 and net>=1]
        for e in targets:
            if e["kind"]=="ink":
                r = samples[e["src"]]
                e["box"] = r[4:]
                e["onset_weight"] = r[3]
    used = set()
    for e in sorted(targets,key=lambda x:(not x["label"],-x["weight"])):
        def distance(m):
            return sum(abs(x-y) for x,y in zip(e["box"],m["box"]))/4
        options = [(abs(m["at"]-e["at"])+distance(m)/(48 if e["kind"]=="ink" else 200),j,m) for j,m in enumerate(measured)
                   if j not in used and m["kind"]==e["kind"] and abs(m["at"]-e["at"])<1.6
                   and (e["kind"]=="page" or distance(m)<32)]
        if not options:
            e["status"]="unresolved"
            continue
        _,j,m = min(options)
        used.add(j)
        e["measured"]=m["at"]
        e["delta"]=round(m["at"]-e["at"],3)
        e["status"]="matched" if abs(e["delta"])<=.45 else "inspect"
    return dict(rate=observed["rate"],measured=simplify_events(measured),
                counts={k:sum(e["status"]==k for e in targets) for k in ("matched","unresolved","inspect")},
                events=targets, unchecked_anchors=unchecked, audio=observed.get("audio_check"))


def verify(job,state,sync,token):
    job.put(HERE/"screen.py","screen.py")
    job.shell("ulimit -c 0 && python3 -IB screen.py output")
    job.get("observed.json",state/("observed-"+token+".json"))
    quality = compare(sync,read(state/("observed-"+token+".json")),read(state/"screen.json"))
    quality["token"]=token
    save(state/("sync-check-"+token+".json"),quality)
    print("Observed screen events:",quality["counts"],flush=True)
    if quality["audio"] and quality["audio"]["failed"]:
        raise ValueError("Decoded speech timing check failed")
    points = []
    offset = 0
    for row in sync["units"]:
        for anchor in row["anchors"]:
            if anchor["method"]=="explicit" and anchor["kind"]=="ink":
                points.append(round(min((offset+anchor["frame"])/FPS+.28,(offset+row["frames"]-1)/FPS),3))
        offset += row["frames"]
    if points:
        points = points[::max(1, math.ceil(len(points)/60))]
        save(state/("points-"+token+".json"),points)
        job.put(state/("points-"+token+".json"),"points.json")
        job.shell("ulimit -c 0 && python3 -IB screen.py output-stills")
        job.get("stills.jpg",state/("stills-"+token+".jpg"))
    return quality
