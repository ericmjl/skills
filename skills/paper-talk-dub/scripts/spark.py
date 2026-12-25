"""Short-lived, journaled DGX jobs. No global cleanup or shared service changes."""
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import uuid

HOST = os.environ.get("PAPER_TALK_GPU_HOST", "spark1")
OPTS = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=12", "-o", "ServerAliveInterval=20",
        "-o", "ServerAliveCountMax=3"]
ROOT = "/dev/shm/"
HERE = Path(__file__).resolve().parent


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as src:
        for block in iter(lambda: src.read(2**20), b""):
            h.update(block)
    return h.hexdigest()


def atomic(path, content):
    if path.is_symlink():
        raise ValueError("Refusing linked output")
    tmp = path.with_name(".tmp-" + uuid.uuid4().hex)
    try:
        tmp.write_text(content, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def save(path, data):
    atomic(path, json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def read(path):
    if path.is_symlink() or path.name.startswith(".env"):
        raise ValueError("Unsafe input")
    return json.loads(path.read_text(encoding="utf-8"))


def ssh(cmd):
    return subprocess.check_output(["ssh", *OPTS, HOST, cmd], text=True).strip()


CLEAN = """
import os, shutil, subprocess, sys
from pathlib import Path
name = sys.argv[1]
root = Path('/dev/shm') / name
if root.is_symlink() or (root.exists() and (not root.is_dir() or root.stat().st_uid != os.getuid())):
    raise RuntimeError('Unexpected job path')
def owned():
    output = subprocess.check_output(['docker', 'ps', '-a', '--filter', 'label=paper-talk-dub='+name,
                                      '--format', '{{.Names}}'], text=True)
    return set(output.splitlines()).intersection({name+'-tts', name+'-qa'})
try:
    for task in owned():
        subprocess.run(['docker', 'rm', '-f', task], check=True, stdout=subprocess.DEVNULL)
finally:
    if root.exists():
        shutil.rmtree(root)
if root.exists() or root.is_symlink() or owned():
    raise RuntimeError('Cleanup incomplete')
print('verified:'+name)
"""


def recover(state):
    verified = set()
    for entry in sorted(state.glob("dub-*.json")):
        job = entry.stem
        if not re.fullmatch(r"dub-[0-9a-f]{32}", job) or read(entry) != {"job": job, "host": HOST}:
            raise ValueError("Invalid job record")
        command = shlex.join(["python3", "-IB", "-c", CLEAN, job])
        try:
            if ssh(command) != "verified:" + job:
                raise RuntimeError("Missing cleanup receipt")
        except BaseException:
            print("Cleanup unverified. Keep the recovery record:", entry, flush=True)
            raise
        entry.unlink()
        verified.add(job)
        print("Verified DGX cleanup", job, flush=True)
    return verified


def filename(name):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name):
        raise ValueError("Invalid transfer name")
    return name


class Job:
    def __init__(self, state):
        self.state = state
        self.name = "dub-" + uuid.uuid4().hex
        self.root = ROOT + self.name

    def __enter__(self):
        recover(self.state)
        save(self.state / (self.name + ".json"), {"job": self.name, "host": HOST})
        try:
            ssh("umask 077 && mkdir -- " + self.root)
            return self
        except BaseException:
            recover(self.state)
            raise

    def __exit__(self, *exc):
        self.cleanup_verified = self.name in recover(self.state)

    def shell(self, cmd):
        return ssh("cd " + self.root + " && umask 077 && " + cmd)

    def room(self, needed):
        code = ("import shutil\nfree=shutil.disk_usage('.').free\n"
                "avail=int(open('/proc/meminfo').read().split('MemAvailable:')[1].split()[0])*1024\n"
                f"if min(free,avail)<{int(needed)}: raise RuntimeError('Insufficient DGX memory')")
        self.shell(shlex.join(["python3", "-IB", "-c", code]))

    def put(self, src, name):
        name = filename(name)
        if src.is_symlink() or src.name.startswith(".env"):
            raise ValueError("Unsafe input")
        subprocess.run(["scp", "-q", *OPTS, str(src.resolve()), HOST + ":" + self.root + "/" + name],
                       check=True)
        if self.shell("sha256sum " + name).split()[0] != digest(src):
            raise RuntimeError("Upload mismatch: " + name)

    def get(self, name, dst):
        name = filename(name)
        if dst.is_symlink():
            raise ValueError("Refusing linked output")
        tmp = dst.with_name(".part-" + uuid.uuid4().hex)
        try:
            expected = self.shell("sha256sum " + name).split()[0]
            subprocess.run(["scp", "-q", *OPTS, HOST + ":" + self.root + "/" + name, str(tmp)],
                           check=True)
            if not tmp.stat().st_size or digest(tmp) != expected:
                raise RuntimeError("Download mismatch: " + name)
            os.replace(tmp, dst)
        finally:
            tmp.unlink(missing_ok=True)

    def execute(self, stage):
        if stage not in {"speak", "assemble", "finish"}:
            raise ValueError("Invalid worker stage")
        if not getattr(self, "_worker_uploaded", False):
            self.put(HERE / "worker.py", "worker.py")
            self._worker_uploaded = True
        self.shell("ulimit -c 0 && export TMPDIR=$PWD HOME_ORIGINAL=$HOME && python3 -IB worker.py " + stage)
