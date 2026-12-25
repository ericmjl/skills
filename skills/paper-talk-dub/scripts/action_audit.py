"""Fail closed on unresolved visual conflicts, both before and after assembly."""
import json
import hashlib
import math
import re

from english import tokens
from screen_sync import timed_tokens, locate, interpolate
from spark import read, save, digest


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fingerprint(data):
    body = json.dumps(data, allow_nan=False, sort_keys=True).encode()
    return hashlib.sha256(body).hexdigest()


def contract(plan, results=None):
    if not plan.get("action_review"):
        return
    require(plan.get("screen_sync") is True, "Action review requires a screen scan")
    for i, spec in enumerate(plan["units"]):
        name = f"u{i+1:04d}"
        rules = spec.get("actions", {})
        if results is not None and "transcript" in results[i]:
            from english import differences
            edits = differences(spec["spoken"],results[i]["transcript"])
            negatives = {"not","never","no","without","neither","nor","nothing","nobody"}
            require(not any(negatives.intersection(edit[field].split())
                            for edit in edits for field in ("expected","heard")),
                    name + ": narration negation changed, check pronunciation and regenerate")
        # Verify the visible objects in script order, independently of any subtitle match.
        for field in ("display", "spoken", "heard"):
            if field == "heard":
                if results is None:
                    continue
                heard = timed_tokens(results[i]["words"])
            else:
                heard = [(t,j,j+1,1.) for j,t in enumerate(tokens(spec[field]))]
            positions = []
            for key in rules.get("sequence", []):
                mark = {"phrase":key} if isinstance(key,str) else key
                try:
                    positions.append(locate(heard, mark))
                except ValueError as exc:
                    raise ValueError(f"{name} {field}: {exc}") from exc
            require(all(x < y for x,y in zip(positions,positions[1:])),
                    f"{name}: wrong action order in {field}")
            words = [w[0] for w in heard]
            for phrase in rules.get("exclude", []):
                parts = tokens(phrase)
                require(parts and not any(words[j:j+len(parts)] == parts for j in range(len(words))),
                        f"{name}: unexpected {phrase} in {field}")
        if rules:
            require(rules.get("sequence") and rules.get("object","").strip(),
                    name + ": describe the object and its cues")
            for key in rules.get("bindings", []):
                require(any(tokens(m["phrase"]) == tokens(key) for m in spec.get("anchors", [])),
                        name + ": missing required motion anchor " + key)


def check_captions(srt, audit):
    from cues import to_ms
    blocks = iter(re.split(r"\n\s*\n", srt.strip()))
    block = next(blocks, None)
    for voice in audit["timeline"]:
        start = round(1000*voice["english_start"])
        end = round(1000*voice["english_end"])
        parts = []
        while block:
            _, span, text = block.split("\n", 2)
            left,right = map(to_ms, span.split(" --> "))
            if left >= end:
                break
            require(start <= left and right <= end, voice["id"] + ": captions cross unit boundary")
            parts.extend(text.split())
            block = next(blocks, None)
        require(parts == voice["display"].split(), voice["id"] + ": captions differ from reviewed script")
    require(block is None, "Trailing captions")


def uncovered(event, anchors):
    return (event["kind"]=="ink" and event["signal"]>=100 and
            not any(a["kind"]=="ink" and abs(a["at"]-event["at"])<=.41 for a in anchors))


def freeze(state, previous, source_hash):
    # Preserve the original cue and exact words before the candidate selector can change them.
    old = read(previous/"review.json")
    if "screen" not in old:
        return
    name = "sync-" + old["token"] + ".json"
    require(re.fullmatch(r"sync-[0-9a-f]+\.json",name) and old["screen"]==name, "Invalid old timeline")
    prior = read(previous/name)
    require(prior["source_hash"]==source_hash, "Different source for reference windows")
    windows = [dict(start=row["knots"][0][0], stop=row["knots"][-1][0], cue=m["cue"],
                    source=m["source"], phrase=m["phrase"], prior=m["after"])
               for row in prior["units"] for m in row["matches"]]
    baseline = dict(run=previous.name, token=old["token"], source_hash=source_hash, windows=windows)
    file = state/"fixed-windows.json"
    require(not file.is_symlink(), "Linked reference baseline")
    if file.exists():
        require(read(file)==baseline,"Do not replace the reference baseline")
    else:
        save(file,baseline)


def replay(state, plan, timing, results):
    from bisect import bisect_right
    from screen_sync import gap
    file = state/"fixed-windows.json"
    require(not file.is_symlink(),"Linked reference baseline")
    if not file.exists():
        return
    baseline = read(file)
    require(baseline["source_hash"]==timing["source_hash"],"Changed reference source")
    timing["baseline"] = dict(run=baseline["run"],token=baseline["token"],digest=fingerprint(baseline))
    rows = timing["units"]
    starts = [row["knots"][0][0] for row in rows]
    words = [timed_tokens(result["words"]) for result in results]
    for entry in baseline["windows"]:
        a,b = entry["source"]
        i = bisect_right(starts,(a+b)/2)-1
        require(0<=i<len(rows),"Reference outside current range")
        row = rows[i]
        case = dict(entry, status="boundary", after=None)
        row.setdefault("fixed",[]).append(case)
        if starts[i]!=entry["start"] or row["knots"][-1][0]!=entry["stop"]:
            continue
        mark = {"phrase":entry["phrase"]}
        key = str(entry["cue"])+":"+entry["phrase"]
        replacement = plan["units"][i].get("replacements",{}).get(key)
        try:
            locate(words[i],mark)
            if tokens(entry["phrase"])!=entry["phrase"].split():
                raise ValueError("Retokenized cue")
            case["status"]="exact"
        except ValueError:
            if not replacement:
                case["status"]="missing"
                continue
            mark = {"phrase":replacement} if isinstance(replacement,str) else replacement
            case["status"]="replacement"
        if case["status"]=="exact" and replacement:
            # Preserve the literal score when the same wording now refers to a different object.
            literal = [locate(words[i],dict(mark,edge=edge)) for edge in ("start","end")]
            case.update(status="retargeted",literal_voice=literal,
                        literal_after=gap(dict(source=entry["source"],voice=literal),row["knots"]))
            mark = {"phrase":replacement} if isinstance(replacement,str) else replacement
        case["current"] = mark
        case["voice"] = [locate(words[i],dict(mark,edge=edge)) for edge in ("start","end")]
        case["after"] = gap(case,row["knots"])


def queue(plan, timing, audit):
    """Keep evidence for every unit, including skipped automatic corrections."""
    items = {}
    for spec, row, voice in zip(plan["units"], timing["units"], audit["timeline"], strict=True):
        reasons = list(row["flags"])
        if any("timing_review" in flag for flag in voice["review"]):
            reasons.append("caption_review")
        if any(set(flag) & {"expected","heard","check_display_numbers"} for flag in voice["review"]):
            reasons.append("speech_review")
        if any("check_visual_duration_ratio" in flag for flag in voice["review"]):
            reasons.append("duration_review")
        hits = [h for h in row["matches"] if abs(h["after"]) > 1]
        anchors = row["anchors"]
        cues = [e for e in row["events"] if e["kind"] != "pointer"]
        if any(e["kind"]=="page" for e in cues):
            reasons.append("page_boundary")
        if any(uncovered(e,anchors) for e in cues):
            reasons.append("unbound_mark")
        if any(m["method"]=="explicit" for m in anchors):
            reasons.append("explicit_anchor")
        if any(m["method"]=="visual_phrase" for m in anchors):
            reasons.append("automatic_anchor")
        if spec.get("actions"):
            reasons.append("object_check")
        if spec.get("revisit"):
            reasons.append("previous_finding")
        if spec.get("auto") is False and cues:
            reasons.append("manual_timing")
        fixed = [m for m in row.get("fixed",[]) if m["status"]!="exact" or
                 abs(m["prior"])>2 or abs(m["after"])>2]
        if fixed:
            reasons.append("baseline_review")
        if reasons:
            items[voice["id"]] = dict(reasons=reasons, mismatches=hits, anchors=anchors,
                events=cues, fixed=fixed, script=voice["display"], action=spec.get("actions"),
                previous=spec.get("revisit"), speech=voice["review"])
    return dict(token=audit["token"], units=len(audit["timeline"]), items=items)


def decision(state, stage, report):
    token = report["token"]
    file = state / (stage + "-decisions-" + token + ".json")
    require(file.is_file(), "Missing operator review: " + file.name)
    answers = read(file)
    require(answers.get("token")==token and answers.get("review_hash")==fingerprint(report),
            "Stale review: " + file.name)
    notes = answers["items"]
    expected = report["items"]
    require(set(notes)==set(expected), "Review all open cases: " + str(sorted(set(expected)-set(notes))))
    seen = set()
    for key,item in notes.items():
        allowed = ("timed","context","rewritten") if stage=="pre" else ("observed",)
        require(item.get("result") in allowed, key + ": blocked case")
        note = " ".join(item.get("evidence","").split())
        require(len(note)>=18 and note not in seen, key + ": missing or repeated evidence")
        seen.add(note)
        if stage=="pre":
            require("speed" not in expected[key]["reasons"], key + ": revise extreme motion speeds")
            for m in expected[key].get("fixed",[]):
                if m["status"]=="retargeted":
                    require(str(m["cue"]) in note,key + ": document changed object for "+str(m["cue"]))
                if m["after"] is None or abs(m["after"])>2:
                    require(item.get("result")=="context" and str(m["cue"]) in note,
                            key + ": resolve or document reference cue " + str(m["cue"]))
            if item["result"]=="timed":
                require(expected[key]["anchors"], key + ": no anchors")
    return digest(file)


def preflight(state, plan, timing, audit, check=False):
    report = queue(plan, timing, audit)
    if check:
        return decision(state,"pre",report)
    save(state/("pre-review-"+audit["token"]+".json"),report)
    print("Review units requiring evidence:",len(report["items"]),flush=True)


def sample_plan(plan, timing, audit, quality):
    require(quality["token"]==audit["token"] and quality.get("audio") and
            not quality["audio"]["failed"] and len(quality["audio"]["units"])==len(timing["units"]),
            "Incomplete decoded-audio verification")
    items = {}
    # Pair actual motion samples with the words, including missing and ambiguous detections.
    for spec,row,voice in zip(plan["units"],timing["units"],audit["timeline"],strict=True):
        first,last=row["knots"][0][0],row["knots"][-1][0]
        start=voice["english_start"]
        cases={}
        for mark in row["anchors"]:
            near = [e for e in quality["events"] if e["kind"]==mark["kind"] and
                    abs(e["src"]-mark["at"])<=.41 and first<=e["src"]<last]
            event=min(near,key=lambda e:abs(e["src"]-mark["at"])) if near else {}
            if spec.get("actions") or event.get("status")!="matched":
                cases[mark["at"]]=mark["phrase"]
        for event in row["events"]:
            if event["kind"] in ("page","ink"):
                if not any(e["kind"]==event["kind"] and e["src"]==event["at"]
                           and e["status"]=="matched" for e in quality["events"]):
                    if not any(m["kind"]==event["kind"] and abs(m["at"]-event["at"]) < .001
                               and m["at"] in cases for m in row["anchors"]):
                        cases.setdefault(event["at"],event["kind"])
        for m in row.get("fixed",[]):
            if (m["status"]=="retargeted" or abs(m["prior"])>2 or
                    m["after"] is None or abs(m["after"])>2):
                at = sum(m["source"])/2
                cases.setdefault(at,"Reference " + str(m["cue"]) + " / " +
                                 m.get("current",{}).get("phrase",m["phrase"]))
        for sample in spec.get("proof",[]):
            point = sample["at"]
            require(math.isfinite(point) and first<=point<last, "Proof time outside unit")
            cases[point]=sample["label"]
        if spec.get("actions") and not row["anchors"] and not spec.get("proof"):
            cases[(first+last)/2]=spec["actions"]["object"]
        for j,(point,label) in enumerate(sorted(cases.items()),1):
            expected=start+interpolate(row["knots"],point)
            before=max(0.,expected-.24)
            after=min(audit["duration"]-.025,expected+.38)
            items[f'{voice["id"]}-{j}']=dict(source=point,label=label,at=round(expected,3),
                    points=[round(before,3),round(after,3)])
    return items


def capture(job, state, plan, timing, audit, quality):
    cases=sample_plan(plan,timing,audit,quality)
    token=audit["token"]
    shots={}
    entries=list(cases.items())
    for pos in range(0,len(entries),6):
        picks=entries[pos:pos+6]
        base=f"proof-{token}-{pos//6+1:03d}"
        path=state/(base+".json")
        save(path,[p for _,item in picks for p in item["points"]])
        job.put(path,"points.json")
        job.shell("ulimit -c 0 && python3 -IB screen.py output-stills")
        filename=base+".jpg"
        job.get("stills.jpg",state/filename)
        shots[filename]=digest(state/filename)
        for j,(_,item) in enumerate(picks,1):
            item.update(sheet=filename,row=j)
    return dict(token=token,items=cases,stills=shots,quality=fingerprint(quality))


def release(state, receipt):
    token=receipt["token"]
    post=read(state/("post-review-"+token+".json"))
    require(post["token"]==token and receipt["post_hash"]==fingerprint(post) and
            receipt["hashes"]==post["outputs"],"Staged evidence changed")
    require(post["quality"]==fingerprint(read(state/("sync-check-"+token+".json"))),
            "Decoded checks changed")
    require(post["audit"]==fingerprint(read(state/"review.json")), "Reviewed timeline changed")
    require(post["plan"]==fingerprint(read(state/"plan.json")) and
            post["pre"]==digest(state/("pre-decisions-"+token+".json")),
            "Plan or review changed since assembly")
    for filename,checksum in post["stills"].items():
        require(re.fullmatch(r"proof-[a-f0-9]+-[0-9]+\.jpg",filename) and
                not (state/filename).is_symlink() and digest(state/filename)==checksum,
                "Invalid output frame evidence")
    return decision(state,"post",post)
