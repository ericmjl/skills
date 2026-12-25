"""Pin the approved A reference and share one verified local prompt between projects."""
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from spark import HERE, digest, read, save
from worker import REV

LIBRARY = Path(os.environ.get("PAPER_TALK_VOICE_LIBRARY", str(Path.home() / ".local/share/paper-talk-dub"))).expanduser()
PROFILE = HERE.parent / "references" / "voice-a.json"
DEFAULT = {"profile": "experiment-a"}


def identity():
    return {"profile": DEFAULT["profile"], "config_sha256": digest(PROFILE), "revision": REV}


def verified(path, checksum):
    if path.is_symlink() or not path.is_file() or digest(path) != checksum:
        raise ValueError("Missing or changed approved A voice file: " + str(path))
    return path


def locate():
    config = read(PROFILE)
    if config["name"] != DEFAULT["profile"] or LIBRARY.is_symlink() or not LIBRARY.is_dir():
        raise ValueError("Approved A voice library unavailable")
    root = LIBRARY / "_voice"
    folder = root / DEFAULT["profile"]
    if root.is_symlink() or folder.is_symlink():
        raise ValueError("Linked voice library is unsafe")
    if folder.exists():
        receipt = read(folder / "profile.json")
        if receipt["identity"] != identity():
            raise ValueError("Voice profile or model revision changed. Preserve the original A profile")
        return verified(folder / "voice.safetensors", receipt["prompt_sha256"]), "voice.safetensors"
    src = LIBRARY / config["source"]
    if not src.resolve().is_relative_to(LIBRARY.resolve()) or src.suffix != ".mp4":
        raise ValueError("Invalid approved reference path")
    return verified(src, config["sha256"]), "source.mp4"


@contextmanager
def reference(src, ref):
    if ref != DEFAULT:
        # Preserve explicitly prepared legacy runs without enrolling their voice.
        yield src, "source.mp4", ref, None
        return
    locate()
    root = LIBRARY / "_voice"
    root.mkdir(mode=0o700, exist_ok=True)
    fd = os.open(root / "experiment-a.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        upload, name = locate()
        if name == "voice.safetensors":
            fcntl.flock(fd, fcntl.LOCK_UN)
        config = read(PROFILE)
        request = {key: config[key] for key in ("start", "end", "text")}
        request.update(identity=identity(), cached=(name == "voice.safetensors"))
        yield upload, name, request, root if not request["cached"] else None
    finally:
        os.close(fd)


def retain(job, root, request):
    if root is None:
        return
    target = root / DEFAULT["profile"]
    with TemporaryDirectory(dir=root, prefix=".building-a-") as tmp:
        stage = Path(tmp)
        wav, prompt = stage / "reference.wav", stage / "voice.safetensors"
        job.get("ref.wav", wav)
        job.get("voice.safetensors", prompt)
        if target.exists() or target.is_symlink() or request["identity"] != identity():
            raise ValueError("Voice library changed during enrollment")
        save(stage / "profile.json", dict(identity=identity(), reference=read(PROFILE),
                                          prompt_sha256=digest(prompt), wav_sha256=digest(wav)))
        stage.rename(target)
    print("Saved verified local A voice profile:", target)
