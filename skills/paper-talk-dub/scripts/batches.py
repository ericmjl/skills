"""Verify and checkpoint TTS results locally, including isolated retry candidates."""
import json
import math
import os
from pathlib import Path
import shutil
import tarfile
from tempfile import NamedTemporaryFile

from english import differences
from spark import digest, read, save
from worker import members

OFFSETS = (0, 73, 210)


def hashes(wav, result):
    return {"audio": digest(wav), "result": digest(result)}


def cached(paths):
    wav, result, receipt = paths
    try:
        return all(p.is_file() for p in paths) and read(receipt) == hashes(wav, result)
    except json.JSONDecodeError:
        return False


def load_progress(paths):
    wav, result, receipt = paths
    checkpoint = receipt.with_suffix(".attempts.json")
    if not checkpoint.exists():
        return {"history": []}
    progress = read(checkpoint)
    if "best" in progress and (not wav.is_file() or not result.is_file()
                               or progress["best"] != hashes(wav, result)):
        return {"history": []}
    return progress


def payload(unit, progress):
    attempt = len(progress["history"])
    return dict(id=unit["id"], spoken=unit["spoken"], attempt=attempt,
                seed=(unit["seed"] + OFFSETS[attempt]) % 2**32)


def inspect_take(unit, result):
    words = result.get("words")
    count = len(unit["spoken"].split())
    samples = result.get("samples")
    if (result.get("rate") != 24000 or type(samples) is not int
            or not max(0.5, count/5.6) < samples/24000 < min(34, count/1.32+3.5)):
        return "Invalid audio duration or sample rate"
    if (not isinstance(words, list) or not words or not isinstance(result.get("transcript"), str)
            or not result["transcript"].strip()):
        return "Missing transcript or word timing"
    try:
        if not any(w["word"].strip() for w in words) or not all(
                math.isfinite(w["start"]) and math.isfinite(w["end"]) and 0 <= w["start"] <= w["end"]
                for w in words):
            return "Invalid word timing"
    except (KeyError, TypeError, AttributeError):
        return "Malformed word timing"
    return None


def commit(unit, paths, progress, archive, entries, row):
    wav, result, receipt = paths
    name = unit["id"]
    if row["seed"] != unit["seed"]:
        raise ValueError("Generation seed mismatch")
    record = dict(seed=row["seed"], batch=row["batch"])
    error = row.get("error") or ("Unknown generation error" if "error" in row else None)
    if not error:
        try:
            with archive.extractfile(entries[name + ".json"]) as source:
                qa = json.load(source)
            error = inspect_take(unit, qa) if isinstance(qa, dict) else "Invalid recognition record"
        except (UnicodeDecodeError, json.JSONDecodeError):
            error = "Unreadable recognition record"
    if error:
        record["error"] = error
    else:
        diffs = differences(unit["spoken"], qa["transcript"])
        record["differences"] = diffs
        score = sum(max(len(item["expected"].split()), len(item["heard"].split())) for item in diffs)
        if "best" not in progress or score < progress["score"]:
            with NamedTemporaryFile(dir=wav.parent, delete=False) as tmp:
                temp = Path(tmp.name)
                try:
                    with archive.extractfile(entries[name + ".wav"]) as source:
                        shutil.copyfileobj(source, tmp)
                    tmp.flush()
                    os.replace(temp, wav)
                finally:
                    temp.unlink(missing_ok=True)
            qa["generation"] = row
            save(result, qa)
            progress.update(score=score, best=hashes(wav, result))
    progress["history"].append(record)
    prior = progress["history"][:-1]
    unchanged = any("differences" in record and record["differences"] == old.get("differences")
                    for old in prior)
    if "best" in progress and (not progress["score"] or unchanged
                               or len(progress["history"]) == len(OFFSETS)):
        # A receipt certifies file integrity only. Unresolved ASR differences stay in review.
        data = read(result)
        data["generation"]["history"] = progress["history"]
        save(result, data)
        save(receipt, hashes(wav, result))
        receipt.with_suffix(".attempts.json").unlink(missing_ok=True)
        return True
    save(receipt.with_suffix(".attempts.json"), progress)
    return False


def receive(archive_path, units, paths, progress):
    ids = {u["id"] for u in units}
    allowed = {"batch.json"} | {name + ext for name in ids for ext in (".wav", ".json")}
    done = set()
    with tarfile.open(archive_path, "r:") as archive:
        entries = members(archive, allowed)
        if "batch.json" not in entries:
            raise ValueError("Missing batch manifest")
        with archive.extractfile(entries["batch.json"]) as src:
            meta = json.load(src)
        if set(meta) != ids:
            raise ValueError("Unexpected batch IDs")
        expected = {"batch.json"} | {name + ext for name in ids if "error" not in meta[name]
                                     for ext in (".wav", ".json")}
        if entries.keys() != expected:
            raise ValueError("Incomplete batch contents")
        for unit in units:
            name = unit["id"]
            if commit(unit, paths[name], progress[name], archive, entries, meta[name]):
                done.add(name)
    return done


def upload_takes(job, state, units, files):
    with NamedTemporaryFile(dir=state, suffix=".tar") as temp:
        with tarfile.open(fileobj=temp, mode="w", dereference=True) as archive:
            for unit, (wav, _, _) in zip(units, files, strict=True):
                if wav.is_symlink() or not wav.is_file():
                    raise ValueError("Invalid local take")
                archive.add(wav, arcname=unit["id"] + ".wav", recursive=False)
        temp.flush()
        job.put(Path(temp.name), "takes.tar")
