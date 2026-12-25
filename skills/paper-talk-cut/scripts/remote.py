"""DGX-only staging and isolated inference. Run from a fresh job directory."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from urllib.request import urlopen

ROOT = Path.cwd()
CACHE = ROOT / "runtime"
HUB = Path(os.environ.get("PAPER_TALK_ASR_CACHE", str(Path.home() / ".cache/huggingface/hub"))).expanduser()
IMAGE = "my-pytorch:latest"
CONTAINER = "pt-" + ROOT.name


def check():
    if ROOT.parent != Path("/dev/shm") or not ROOT.name.startswith("paper-cut-"):
        raise RuntimeError("Invalid job directory")
    if ROOT.stat().st_uid != os.getuid():
        raise RuntimeError("Unexpected job owner")


def run(cmd):
    subprocess.run(list(map(str,cmd)), check=True, stdin=subprocess.DEVNULL,
                   stdout=sys.stderr)


def docker(label, args, env=None, mounts=(), network=False, gpu=False):
    cmd = ["docker","run","--rm","--name",CONTAINER+"-"+label,
           "--user",f"{os.getuid()}:{os.getgid()}","--pull=never"]
    if not network:
        cmd += ["--network","none"]
    if gpu:
        cmd += ["--gpus","all"]
    for key,val in {"HOME":"/tmp","NUMBA_CACHE_DIR":"/tmp/numba","OPENBLAS_NUM_THREADS":"2",
                    "PIP_DISABLE_PIP_VERSION_CHECK":"1","PIP_NO_CACHE_DIR":"1",
                    "PYTHONDONTWRITEBYTECODE":"1", **(env or {})}.items():
        cmd += ["-e",key+"="+val]
    for mount in mounts:
        cmd += ["-v",mount]
    cmd += ["-w","/rt" if network else "/work","--entrypoint","python",IMAGE,"-B",*args]
    run(cmd)


def runtime():
    if Path("runtime.tar").is_file():
        with tarfile.open("runtime.tar","r:") as tar:
            for entry in tar.getmembers():
                path=Path(entry.name)
                if (not path.parts or path.parts[0]!="runtime" or ".." in path.parts
                        or any(s.startswith(".env") for s in path.parts) or not (entry.isfile() or entry.isdir())):
                    raise ValueError("Unexpected runtime member")
            tar.extractall(ROOT, filter="data")
        Path("runtime.tar").unlink()
        return
    (CACHE/"vad").mkdir(parents=True)
    slug = "iic/speech_fsmn_vad_zh-cn-16k-common-onnx"
    meta = "https://modelscope.cn/api/v1/models/"+slug+"/repo/files?Revision=master&Recursive=true"
    manifest = json.load(urlopen(meta, timeout=40))["Data"]["Files"]
    for name in ("model_quant.onnx","config.yaml","am.mvn","configuration.json"):
        info = next(x for x in manifest if x["Path"]==name)
        blob = urlopen("https://modelscope.cn/models/"+slug+"/resolve/master/"+name,timeout=60).read()
        if len(blob)!=info["Size"] or (info.get("Sha256") and hashlib.sha256(blob).hexdigest()!=info["Sha256"]):
            raise RuntimeError("VAD file verification failed")
        (CACHE/"vad"/name).write_bytes(blob)
    packages = {
        "vadpkgs":["funasr-onnx==0.4.12","onnxruntime==1.32.0","kaldi-native-fbank",
                   "sentencepiece","jieba","flatbuffers"],
        "qpkgs":["qwen-asr==0.0.6","transformers==4.57.6","accelerate==1.12.0",
                  "qwen-omni-utils","nagisa==0.2.11","soynlp==0.0.493","sox",
                  "huggingface-hub>=0.34,<1","tokenizers>=0.22,<0.23","safetensors>=0.4",
                  "av>=14","ftfy","einops","dill","pyparsing"],
        "qextra":["DyNet38==2.2","numpy==1.26.4"]
    }
    for key, pkgs in packages.items():
        docker("deps",["-m","pip","install","-q","--no-deps","--target","/rt/"+key,*pkgs],
               mounts=[str(CACHE)+":/rt"],network=True)
    with tarfile.open("runtime.tar","w",dereference=True) as tar:
        tar.add(CACHE, arcname="runtime", filter=lambda item: None if Path(item.name).name.startswith(".env") else item)


def analyse():
    runtime()
    shared = [str(ROOT)+":/work"]
    whisper = Path.home()/".cache/whisper/large-v3.pt"
    if not whisper.is_file():
        raise FileNotFoundError(whisper)
    q = [(HUB/("models--Qwen--Qwen3-"+n),dest) for n,dest in
         [("ASR-1.7B","asr"),("ForcedAligner-0.6B","align")]]
    if any(not (d/"snapshots").is_dir() for d,_ in q):
        raise RuntimeError("Qwen3-ASR or aligner not cached")
    docker("vad",["models.py","vad"],{"PYTHONPATH":"/work/runtime/vadpkgs"},shared)
    docker("whisper",["models.py","whisper"],mounts=shared+[str(whisper)+":/models/large-v3.pt:ro"],gpu=True)
    docker("qwen",["models.py","qwen"],{
        "PYTHONPATH":"/work/runtime/qpkgs:/work/runtime/qextra",
        "HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1"},
        shared+[f"{d}:/{dest}:ro" for d,dest in q],gpu=True)


def extract(source):
    run(["ffmpeg","-nostdin","-loglevel","error","-xerror","-i",source,
         "-map","0:a:0","-af","aresample=16000:async=1:first_pts=0","-ac","1",
         "-c:a","pcm_s16le","speech.wav"])


if __name__ == "__main__":
    check()
    if sys.argv[1]=="analyse":
        extract("source.mov")
        analyse()
    elif sys.argv[1]=="verify":
        Path("speech.wav").unlink(missing_ok=True)
        extract("clip.mov")
        whisper = Path.home()/".cache/whisper/large-v3.pt"
        if not whisper.is_file():
            raise FileNotFoundError(whisper)
        docker("whisper",["models.py","verify"],
               mounts=[str(ROOT)+":/work",str(whisper)+":/models/large-v3.pt:ro"],gpu=True)
    elif sys.argv[1]=="calibrate":
        extract("final.mp4")
        runtime()
        docker("vad",["models.py","calibrate"],{"PYTHONPATH":"/work/runtime/vadpkgs"},
               [str(ROOT)+":/work"])
    elif sys.argv[1]=="preflight":
        run(["docker","image","inspect","--format","{{.Id}}",IMAGE])
        run(["ffmpeg","-v","error","-f","lavfi","-i","color=s=1920x1080:r=60",
             "-frames:v","2","-c:v","h264_nvenc","-f","null","-"])
    else:
        raise ValueError("Unknown mode")
