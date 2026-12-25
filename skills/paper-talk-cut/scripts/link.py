"""Transport for one isolated Spark job. No media processing on the controller."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import uuid

HERE = Path(__file__).resolve().parent
HOST = os.environ.get("PAPER_TALK_GPU_HOST", "spark1")
OPTIONS = ["-o","BatchMode=yes","-o","ConnectTimeout=12","-o","ServerAliveInterval=20",
           "-o","ServerAliveCountMax=3"]
SSH = ["ssh",*OPTIONS,HOST]


def atom(path, data):
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_name(".tmp-" + uuid.uuid4().hex)
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n")
    os.replace(tmp,path)


def read(path):
    return json.loads(Path(path).read_text())


def ssh(cmd):
    return subprocess.run([*SSH,cmd], check=True, text=True, stdout=subprocess.PIPE).stdout.strip()


def clean(job):
    if not re.fullmatch(r"paper-cut-[0-9a-f]{32}",job):
        raise ValueError("Invalid job name")
    script = """import os,shutil,subprocess,sys
from pathlib import Path
job=sys.argv[1]
path=Path('/dev/shm')/job
if path.is_symlink() or (path.exists() and path.stat().st_uid!=os.getuid()):
    raise RuntimeError('Unexpected job directory')
names=['pt-'+job+'-'+s for s in ['vad','whisper','qwen','deps']]
def active():
    return set(subprocess.check_output(['docker','ps','-a','--format','{{.Names}}'],text=True).splitlines()).intersection(names)
for name in active():
    subprocess.run(['docker','rm','-f',name],check=True,stdout=subprocess.DEVNULL)
if path.exists():
    shutil.rmtree(path)
if path.exists() or active():
    raise RuntimeError('Cleanup incomplete')
print('Verified job cleanup',job)
"""
    print(ssh(shlex.join(["python3","-IB","-c",script,job])),flush=True)


class Job:
    def __init__(self, state):
        self.state = state
        self.name = "paper-cut-"+uuid.uuid4().hex
        self.root = "/dev/shm/"+self.name
        self.record = state/"jobs"/(self.name+".json")

    def shell(self, cmd):
        return ssh("cd "+self.root+" && umask 077 && "+cmd)

    def put(self, src, name):
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+",name) or name.startswith("."):
            raise ValueError(name)
        subprocess.run(["scp","-q",*OPTIONS,str(Path(src).resolve()),HOST+":"+self.root+"/"+name],check=True)

    def get(self,name,dst):
        dst = Path(dst)
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_name(".partial-"+uuid.uuid4().hex)
        try:
            size=int(self.shell("stat -c %s -- "+shlex.quote(name)))
            subprocess.run(["scp","-q",*OPTIONS,HOST+":"+self.root+"/"+name,str(tmp)],check=True)
            if not size or tmp.stat().st_size!=size:
                raise RuntimeError("Incomplete transfer: "+name)
            tmp.replace(dst)
        finally:
            tmp.unlink(missing_ok=True)

    def room(self, needed):
        self.shell("python3 -IB -c "+shlex.quote(
            "import shutil; free=shutil.disk_usage('.').free; avail=int(open('/proc/meminfo').read().split('MemAvailable:')[1].split()[0])*1024; "
            "assert min(free,avail)>"+str(int(needed))+", 'Insufficient free memory for this job'"))

    def __enter__(self):
        atom(self.record,dict(job=self.name,host=HOST))
        try:
            ssh("umask 077 && mkdir "+self.root)
            return self
        except BaseException:
            self.close()
            raise

    def close(self):
        clean(self.name)
        self.record.unlink(missing_ok=True)

    def __exit__(self,*exc):
        self.close()


def recover(state):
    for record in (state/"jobs").glob("paper-cut-*.json"):
        if read(record)!=dict(job=record.stem,host=HOST):
            raise ValueError("Invalid recovery entry")
        clean(record.stem)
        record.unlink()


def run_models(j, state, mode):
    if mode not in ("analyse","calibrate"):
        raise ValueError("Invalid processing mode")
    runtime=state/"runtime-arm64-1.tar"
    receipt=state/"runtime-arm64-1.json"
    if runtime.is_symlink() or receipt.is_symlink():
        raise ValueError("Refusing a linked runtime archive")
    for mod in ("models.py","remote.py"):
        j.put(HERE/mod,mod)
    cached=runtime.is_file() and receipt.is_file()
    if cached:
        j.put(runtime,"runtime.tar")
        expected=read(receipt)["sha256"]
        if j.shell("sha256sum runtime.tar").split()[0]!=expected:
            raise ValueError("Invalid runtime digest. Set the archive and receipt aside before retrying.")
    j.shell("python3 -IB remote.py "+mode)
    if not cached:
        value=j.shell("sha256sum runtime.tar").split()[0]
        j.get("runtime.tar",runtime)
        atom(receipt,dict(sha256=value,source="DGX isolated package setup"))


def recognize(state,src,dst,prompt):
    with Job(state) as j:
        j.room(src.stat().st_size*1.5+3_000_000_000)
        j.put(src,"source.mov")
        j.shell("printf %s "+shlex.quote(prompt)+" > prompt.txt")
        run_models(j,state,"analyse")
        for name in ("vad.json","whisper.json","qwen.json"):
            j.get(name,dst/name)
