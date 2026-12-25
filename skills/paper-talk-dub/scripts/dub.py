# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Local text, receipts and transfers only. Run from the video project root."""
import argparse
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import sys
from tempfile import TemporaryDirectory

sys.dont_write_bytecode = True
import batches
from batches import cached
from cues import check_srt, draft
from english import spoken_text
import saved_voice
import screen_sync
import action_audit
import final_audit
from spark import HERE, Job, atomic, digest, read, recover, save


def require(ok, message):
    if not ok:
        raise ValueError(message)


def child(parent, name):
    require(name and not name.startswith(".") and Path(name).name == name and "\\" not in name,
            "Expected a plain, visible name")
    target = parent / name
    require(not target.is_symlink(), "Linked paths are unsafe")
    return target


def directory(parent, name):
    path = child(parent, name)
    path.mkdir(exist_ok=True)
    return path


def source(project, name):
    relative = Path(name)
    require(not relative.is_absolute() and relative.suffix.lower() in (".mp4", ".mov", ".m4v"),
            "Expected a project-relative video path")
    path = project
    for part in relative.parts:
        path = child(path, part)
    require(path.resolve().is_relative_to(project) and path.is_file(), "Missing source")
    return path


def signature(path):
    st = path.stat()
    checksum = digest(path)
    after = path.stat()
    require((st.st_size, st.st_mtime_ns, st.st_ino) == (after.st_size, after.st_mtime_ns, after.st_ino),
            "Source changed during verification")
    return dict(bytes=st.st_size, modified_ns=st.st_mtime_ns, sha256=checksum)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def init(project, args):
    src = source(project, args.source)
    first, stop = args.preview or (0, None)
    if stop is not None:
        require(0 <= first < stop and math.isfinite(stop), "Invalid preview range")
    english = directory(project, "english")
    data = directory(english, "_data")
    base = src.stem + ("_en_preview" if stop is not None else "_en")
    index = 1
    while True:
        name = base + (f"_v{index}" if index > 1 else "")
        folder = child(data, name)
        target = child(english, "preview" if stop is not None else "final")
        if not any(child(target, name + "." + ext).exists() for ext in ("mp4", "srt", "md", "wav")):
            try:
                folder.mkdir()
                break
            except FileExistsError:
                pass
        index += 1
    save(folder / "source.json", dict(source=args.source, signature=signature(src), first=first, stop=stop,
                                      voice_profile=saved_voice.DEFAULT["profile"]))
    save(folder / "review-policy.json", {"action_review":True, "final_check":stop is None})
    save(folder / "plan.json", dict(ref=saved_voice.DEFAULT, screen_sync=True, action_review=True,
                                    units=[dict(start=first, spoken="", display="", seed=212)]))
    print("Run:", name)
    print("Edit:", folder / "plan.json")


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def validate(plan, info):
    ref = plan["ref"]
    if "voice_profile" in info:
        require(ref == saved_voice.DEFAULT and info["voice_profile"] == ref["profile"],
                "Keep the approved A profile for this run")
    if ref != saved_voice.DEFAULT:
        require(isinstance(ref, dict) and set(ref) == {"start", "end", "text"}, "Unknown voice profile")
        require(number(ref["start"]) and number(ref["end"]) and ref["start"] >= 0 and
                5 <= ref["end"] - ref["start"] <= 10, "Check legacy reference times")
        require(isinstance(ref["text"], str) and re.search(r"[\u3400-\u9fff]", ref["text"]),
                "Provide a verbatim Mandarin reference")
    units = []
    previous = -1
    for index, item in enumerate(plan["units"], 1):
        start = item["start"]
        require(number(start) and start > previous and (info["stop"] is None or start < info["stop"]),
                "Check source boundaries")
        for key in ("display", "spoken"):
            require(isinstance(item[key], str) and re.search("[a-zA-Z0-9]", item[key]), "Missing English " + key)
        try:
            spoken = spoken_text(item["spoken"])
        except ValueError as exc:
            raise ValueError(f"Check pronunciation in u{index:04d}: {exc}") from exc
        require(not any(c.isdigit() for c in spoken), "Write out numeric notation in spoken")
        seed = item.get("seed", 212)
        require(type(seed) is int and 0 <= seed < 2**32, "Invalid seed")
        units.append(dict(id=f"u{index:04d}", start=start, display=item["display"].strip(),
                          spoken=spoken, seed=seed))
        previous = start
    require(units and units[0]["start"] == info["first"], "First unit must start at the selected boundary")
    action_audit.contract(plan)
    return units


def take_files(folder, key):
    return [child(folder, key + suffix) for suffix in (".wav", ".json", ".ok")]


# Previous installed recipe. Reuse only integrity-checked takes with an identical
# source, voice, normalized text and seed. Loudness code is not a voice input.
PREVIOUS_RECIPE = ["399f08c97a2eb58d52ef980fbc89004ee53a09631e85d86f532400c1e3d819f5",
                   "a5346b71887a59768802d237373cd284d8662547a6f3f890f40f79693522dfee"]


def resolve_files(takes, info, ref, units):
    recipe = ["qwen-icl-whisper-v2", digest(HERE / "voice.py"), saved_voice.REV]
    voice_key = saved_voice.identity() if ref == saved_voice.DEFAULT else ref
    files = []
    for unit in units:
        args = [info, voice_key, unit["spoken"], unit["seed"]]
        paths = take_files(takes, fingerprint([recipe, *args]))
        if not paths[2].exists():
            old = take_files(takes, fingerprint([PREVIOUS_RECIPE, *args]))
            if cached(old):
                paths = old
        files.append(paths)
    return files


def synthesize(state, src, info, ref, units, files):
    # Identical text and seed share a cache key, even when the display or timing differs.
    seen, paths, progress, pending, blocked = set(), {}, {}, [], []
    for unit, group in zip(units, files, strict=True):
        if group[0] in seen or cached(group):
            continue
        seen.add(group[0])
        name = unit["id"]
        paths[name] = group
        progress[name] = batches.load_progress(group)
        if len(progress[name]["history"]) >= len(batches.OFFSETS):
            blocked.append(name)
        else:
            pending.append(unit)
    if pending:
        request = child(state, "request.json")
        print("New takes:", len(pending), flush=True)
        with saved_voice.reference(src, ref) as (upload, name, voice, enrollment), Job(state) as job:
            job.room(upload.stat().st_size + 15_000_000_000)
            job.put(upload, name)
            job.put(HERE / "voice.py", "voice.py")
            while pending:
                count = 20 if enrollment else 42
                selected, pending = pending[:count], pending[count:]
                payload = [batches.payload(u, progress[u["id"]]) for u in selected]
                save(request, dict(ref=voice, units=payload))
                job.put(request, "request.json")
                job.execute("speak")
                if enrollment:
                    saved_voice.retain(job, enrollment, voice)
                    voice = dict(voice, cached=True)
                    enrollment = None
                with TemporaryDirectory(dir=state, prefix=".batch-") as temp:
                    archive = Path(temp) / "batch.tar"
                    job.get("batch.tar", archive)
                    done = batches.receive(archive, payload, paths, progress)
                for unit in selected:
                    key = unit["id"]
                    if key not in done:
                        if len(progress[key]["history"]) < len(batches.OFFSETS):
                            pending.append(unit)
                        else:
                            blocked.append(key)
                print("Verified takes:", len(done), "remaining:", len(pending), "failed:", len(blocked),
                      flush=True)
        require(signature(src) == info["signature"], "Source changed during synthesis")
    elif not blocked:
        print("Reusing all verified takes")
    if blocked:
        raise ValueError("No usable take after bounded retries. Check text or change seed: " + ", ".join(blocked))


def review(state, info, units, files, src, plan):
    require(all(cached(paths) for paths in files), "Run speak to refresh missing or changed takes")
    results = [read(p[1]) for p in files]
    action_audit.contract(plan, results)
    timing = screen_sync.build(state, src, info, plan, units, results) if plan.get("screen_sync") else None
    if plan.get("action_review"):
        action_audit.replay(state,plan,timing,results)
    report, srt = draft(units, results, timing["units"] if timing else None)
    for i, (row, paths) in enumerate(zip(report, files, strict=True)):
        row["audio"] = "takes/" + paths[0].name
        end = units[i+1]["start"] if i+1 < len(units) else info["stop"]
        if timing:
            end = end if end is not None else timing["source_stop"]
            curve = timing["units"][i]
            row["knots"] = curve["knots"]
            row["hold_frames"] = curve["hold_frames"]
            if curve["flags"]:
                row["review"].append({"screen_review": curve["flags"]})
        if end is not None:
            scale = (row["frames"]/60)/(end-row["source_start"])
            row["visual_duration_ratio"] = round(scale, 3)
            if not 0.80 < scale < 1.25:
                row["review"].append({"check_visual_duration_ratio": round(scale, 3)})
    material = [info, report, [read(paths[2]) for paths in files]]
    if timing:
        material.append(timing)
    if plan.get("action_review"):
        material.append(plan)
    token = fingerprint(material)[:16]
    if timing:
        save(child(state,"sync-"+token+".json"), timing)
    captions = child(state, "captions-" + token + ".srt")
    if not captions.exists():
        atomic(captions, srt)
    selected = info["stop"]-info["first"] if info["stop"] is not None else None
    audit = dict(token=token, captions=captions.name, timeline=report, duration=report[-1]["english_end"],
                 selected_source_seconds=selected)
    if timing:
        audit["screen"] = "sync-"+token+".json"
    return audit


def deliver(state, token, destinations, pending):
    expected = read(pending)
    require(expected["token"] == token and expected["run"] == state.name, "Staged version changed")
    final = read(child(state, "source.json"))["stop"] is None
    formats = {"srt", "md" if final else "wav", "mp4"}
    require(set(expected["hashes"]) == set(destinations) == formats, "Changed delivery set")
    if final:
        require("post_hash" in expected and "final_hash" in expected,
                "Missing final verification. Start a new full revision and reuse eligible takes")
    checks = {}
    if "post_hash" in expected:
        checks.update(post_hash=expected["post_hash"], post_decisions=action_audit.release(state, expected))
    if final:
        checks.update(final_hash=expected["final_hash"], final_decisions=final_audit.release(state, expected))
    staged = {ext: child(state, f"{token}.{ext}") for ext in destinations}
    require(all(digest(p) == expected["hashes"][ext] for ext, p in staged.items()), "Staged file changed")
    created = []
    try:
        for ext, dst in destinations.items():
            if dst.exists():
                require(digest(dst) == expected["hashes"][ext], "Output collision. Keep existing files")
                continue
            src = staged[ext]
            try:
                os.link(src, dst)
                created.append((dst, src.stat()))
            except FileExistsError:
                raise
            except OSError:
                # External drives may not support hard links. Exclusive creation never replaces another file.
                with src.open("rb") as inp, dst.open("xb") as out:
                    created.append((dst, os.fstat(out.fileno())))
                    shutil.copyfileobj(inp, out, 2**20)
            require(digest(dst) == expected["hashes"][ext], "Local delivery mismatch")
        save(child(state, "delivered.json"), dict(token=token, report=token+".json",
                                                video=str(destinations["mp4"]), hashes=expected["hashes"], **checks))
    except BaseException:
        for dst, original in reversed(created):
            if dst.exists() and os.path.samestat(dst.lstat(), original):
                dst.unlink()
        raise
    pending.unlink()
    for path in staged.values():
        path.unlink()
    if expected.get("assembly") and checkpoint(state, expected["assembly"]):
        for name in (*PARTS, "assembly.ok"):
            child(state, name).unlink()
    print("Delivered:", destinations["mp4"])


PARTS = ("picture.h264", "mono.wav", "assembly.json")


def checkpoint(state, key):
    record = child(state, "assembly.ok")
    if not record.is_file():
        return False
    try:
        receipt = read(record)
        if receipt.get("key") != key:
            return False
        return all(child(state, name).is_file() and digest(child(state, name)) == receipt["hashes"][name]
                   for name in PARTS)
    except (json.JSONDecodeError, KeyError):
        return False


def assemble(job, state, src, units, files, key, frames):
    if checkpoint(state, key):
        print("Resuming verified picture and PCM", flush=True)
        for name in PARTS:
            job.put(child(state, name), name)
        return
    job.put(src, "source.mp4")
    batches.upload_takes(job, state, units, files)
    job.execute("assemble")
    for name in PARTS:
        job.get(name, child(state, name))
    report = read(child(state, "assembly.json"))
    require(report["key"] == key and report["frames"] == frames, "Assembly mismatch")
    save(child(state, "assembly.ok"), dict(key=key, hashes={name: digest(child(state, name)) for name in PARTS}))


def render(state, src, info, units, files, audit, token, plan):
    require(token == audit["token"] and read(child(state, "review.json")) == audit,
            "Review the latest transcript and timing before rendering")
    final = info["stop"] is None
    gated = plan.get("action_review")
    if final:
        require(gated is True and "screen" in audit,
                "Full editions require screen and final checks. Initialize a new revision")
    if gated:
        timing = read(child(state,audit["screen"]))
        evidence = action_audit.preflight(state,plan,timing,audit,True)
    srt = child(state, audit["captions"]).read_text(encoding="utf-8-sig")
    check_srt(srt, audit["duration"])
    if gated:
        action_audit.check_captions(srt,audit)
    target = directory(state.parent.parent, "final" if final else "preview")
    formats = ("srt", "md" if final else "wav", "mp4")
    destinations = {ext: child(target, state.name + "." + ext) for ext in formats}
    if final:
        metadata = child(state, "publish.md").read_text(encoding="utf-8")
        for heading in ("Title", "Description", "Chapters"):
            require(re.search(r"(?m)^# " + heading + r"\s*\n[ \t]*[^\s#]", metadata), "Check publish.md")
        final_audit.chapters(metadata, audit["duration"])
    pending = child(state, "delivery-pending.json")
    require(not pending.exists(), "Resume pending delivery first")
    require(not any(p.exists() for p in destinations.values()), "Output exists. Start a new version")
    chunks = [dict(id=u["id"], start=u["start"], samples=row["samples"], frames=row["frames"])
              for u, row in zip(units, audit["timeline"], strict=True)]
    if "screen" in audit:
        for chunk, row in zip(chunks,audit["timeline"],strict=True):
            chunk.update(knots=row["knots"],hold_frames=row["hold_frames"])
    request = child(state, "request.json")
    key = fingerprint(["1080p60-screen-v1" if "screen" in audit else "1080p60-v1",
                       info, chunks, [read(p[2])["audio"] for p in files]])
    save(request, dict(units=chunks, stop=info["stop"], key=key))
    video, stereo, report = [child(state, f"{token}.{ext}") for ext in ("mp4", "wav", "json")]
    with Job(state) as job:
        size = info["signature"]["bytes"]
        job.room(size*3 + 4_000_000_000 + int(audit["duration"]*1_000_000))
        job.put(request, "request.json")
        frames = sum(c["frames"] for c in chunks)
        print("Assembling reviewed timeline:", frames, "frames", flush=True)
        assemble(job, state, src, units, files, key, frames)
        print("Running two-pass audio normalization", flush=True)
        job.execute("finish")
        job.get("report.json", report)
        encoding_hash = digest(report)
        result = read(report)
        require(result["frames"] == frames, "Frame mismatch")
        require(abs(float(result["loudness"]["input_i"]) + 14) <= 0.2
                and float(result["loudness"]["input_tp"]) <= -1.5, "Invalid loudness report")
        if "screen" in audit:
            print("Rescanning rendered video and checking decoded audio", flush=True)
            timing = read(child(state,audit["screen"]))
            quality = screen_sync.verify(job,state,timing,token)
            if gated:
                post = action_audit.capture(job,state,plan,timing,audit,quality)
        job.get("output.mp4", video)
        if final:
            print("Checking the full encoded MP4 and collecting listening samples", flush=True)
            last = final_audit.capture(job, state, audit, plan, metadata, srt)
        else:
            job.get("stereo.wav", stereo)
    require(signature(src) == info["signature"], "Source changed during render")
    atomic(child(state, token+".srt"), srt)
    if final:
        atomic(child(state, token+".md"), metadata)
    hashes = {ext: digest(child(state, token+"."+ext)) for ext in formats}
    receipt = dict(token=token, run=state.name, hashes=hashes, assembly=key)
    if gated:
        post.update(outputs=hashes, plan=action_audit.fingerprint(plan), pre=evidence,
                    audit=action_audit.fingerprint(audit))
        receipt["post_hash"] = action_audit.fingerprint(post)
        save(child(state,"post-review-"+token+".json"),post)
    if final:
        require(job.cleanup_verified, "Missing cleanup confirmation for the final review job")
        last.update(cleanup_verified=job.name, encoding_hash=encoding_hash)
        final_audit.seal(state, receipt, last)
    save(pending,receipt)
    if final:
        print("Review audio and screen for every final sample:", len(last["items"]),
              "in", state/f"final-review-{token}.json")
    if gated:
        print("Staged for frame review:",len(post["items"]),"checks. No delivery until verified.")
        return
    deliver(state, token, destinations, pending)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    new = commands.add_parser("init")
    new.add_argument("--source", required=True, help="Project-relative path to the finished source video")
    new.add_argument("--preview", type=float, nargs=2, metavar=("START", "END"))
    for name in ("check", "scan", "reuse", "speak", "render", "cleanup"):
        action = commands.add_parser(name)
        action.add_argument("run")
        if name == "reuse":
            action.add_argument("--from-run",required=True)
        if name == "render":
            action.add_argument("--reviewed", required=True, help="Token from the reviewed review.json")
    args = parser.parse_args()
    project = Path.cwd().resolve()
    if args.action == "init":
        init(project, args)
        return
    state = child(child(child(project, "english"), "_data"), args.run)
    lock = os.open(child(state, "run.lock"), os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == "cleanup":
            recover(state)
            return
        if args.action != "check":
            recover(state)
        info = read(child(state, "source.json"))
        src = source(project, info["source"])
        require(signature(src) == info["signature"], "Source changed. Initialize a new run")
        if args.action == "scan":
            require(not child(state,"delivered.json").exists() and not child(state,"delivery-pending.json").exists(),
                    "Start a new run before scanning a delivered project")
            return screen_sync.scan(state, src, info)
        plan = read(child(state, "plan.json"))
        if child(state,"review-policy.json").exists():
            require(plan.get("action_review") is True, "Preserve action_review in this run")
        units = validate(plan, info)
        if args.action == "check":
            if plan["ref"] == saved_voice.DEFAULT:
                _, name = saved_voice.locate()
                print("Approved voice A:", "cached" if name == "voice.safetensors" else "ready for first use")
            for unit, original in zip(units, plan["units"], strict=True):
                if unit["spoken"] != original["spoken"].strip():
                    print("Pronunciation", unit["id"], unit["spoken"])
            print("Validated units:", len(units))
            return
        require(not child(state, "delivered.json").exists(), "Already delivered. Start a new version")
        pending = child(state, "delivery-pending.json")
        if pending.exists():
            if plan.get("action_review"):
                require("post_hash" in read(pending),"Missing action verification")
            require(args.action == "render", "Finish pending delivery first")
            # The staged artifacts are immutable. They can predate the current TTS recipe.
            audit = read(child(state, "review.json"))
            require(args.reviewed == audit["token"] == read(pending)["token"], "Check pending token")
            final = info["stop"] is None
            target = directory(state.parent.parent, "final" if final else "preview")
            outputs = {ext: child(target, state.name + "." + ext)
                       for ext in ("srt", "md" if final else "wav", "mp4")}
            return deliver(state, args.reviewed, outputs, pending)
        takes = directory(state, "takes")
        files = resolve_files(takes, info, plan["ref"], units)
        if args.action == "reuse":
            old = child(state.parent,args.from_run)
            staged = child(old,"delivery-pending.json")
            require(old != state and read(child(old,"source.json")) == info and
                    (child(old,"delivered.json").is_file() or
                     (staged.is_file() and read(staged).get("run")==old.name and "post_hash" in read(staged))),
                    "Reuse only verified takes from a delivered or staged run for the same source")
            if plan.get("action_review"):
                action_audit.freeze(state,old,info["signature"]["sha256"])
            scan = child(old,"screen.json")
            dest = child(state,"screen.json")
            if plan.get("screen_sync") and not dest.exists() and scan.is_file():
                data = read(scan)
                if data["source_hash"] == info["signature"]["sha256"] and data["first"] == info["first"]:
                    save(dest,data)
            other = resolve_files(child(old,"takes"),info,plan["ref"],units)
            copied = 0
            for group in other:
                if not cached(group):
                    continue
                for path in group:
                    dest = child(takes,path.name)
                    if dest.exists():
                        require(digest(dest)==digest(path),"Cache conflict")
                    else:
                        with path.open("rb") as inp, dest.open("xb") as out:
                            shutil.copyfileobj(inp,out)
                require(cached([child(takes,p.name) for p in group]),"Invalid imported take")
                copied += 1
            print("Verified matching takes:",copied)
            return
        if plan.get("screen_sync"):
            require(child(state,"screen.json").is_file(),"Run scan before generating synchronized speech")
        if args.action == "speak":
            synthesize(state, src, info, plan["ref"], units, files)
        audit = review(state, info, units, files, src, plan)
        require(read(child(state, "plan.json")) == plan, "Plan changed. Refresh review")
        if args.action == "speak":
            save(child(state, "review.json"), audit)
            if plan.get("action_review"):
                action_audit.preflight(state,plan,read(child(state,audit["screen"])),audit)
            print("Review English audio, transcript, timing and captions:", state / "review.json")
        else:
            render(state, src, info, units, files, audit, args.reviewed, plan)
    finally:
        os.close(lock)


def terminate(signum, frame):
    raise KeyboardInterrupt("Interrupted")


if __name__ == "__main__":
    os.umask(0o077)
    signal.signal(signal.SIGTERM, terminate)
    signal.signal(signal.SIGHUP, terminate)
    main()
