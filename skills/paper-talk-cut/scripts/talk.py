# /// script
# requires-python = ">=3.10"
# dependencies = ["pypdf", "opencc-python-reimplemented"]
# ///
"""Local recording queue and artifact transport. Media work runs on spark1."""
import argparse
import contextlib
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
import uuid

from link import HERE, Job, atom, read, recognize, recover, run_models
import language
import records
import wordcheck

EXT={".mov",".mp4",".mkv",".m4v"}
RUNTIME=3


def key(path):
    name=path.stem
    stamp=re.search(r"(\d{4}-\d\d-\d\d)(?: at | )(\d{1,2})[.-](\d\d)[.-](\d\d)\s*(AM|PM)?",name,re.I)
    if stamp:
        date,h,m,s,ampm=stamp.groups()
        hour=int(h)
        if ampm:
            hour=hour%12+12*(ampm.upper()=="PM")
        return (0,date,hour,int(m),int(s),name)
    return (1,re.sub(r"\d+",lambda x:x[0].zfill(12),name.casefold()),name)


def safe(path):
    if path.is_symlink():
        raise ValueError(f"Unexpected link: {path}")
    return path


def fingerprint(path):
    st=safe(path).stat()
    return [st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_ino]


def digest(path):
    return hashlib.sha256(safe(path).read_bytes()).hexdigest()


def active(path):
    cmd=shutil.which("lsof")
    if not cmd:
        raise RuntimeError("lsof required to distinguish open recordings")
    result=subprocess.run([cmd,"-Fnfa","--",str(path)],capture_output=True,text=True)
    if result.returncode not in (0,1) or (result.returncode and result.stderr.strip()):
        raise RuntimeError("Cannot check recording handles: "+result.stderr)
    return any(s in ("aw","au") for s in result.stdout.splitlines())


class Session:
    def __init__(self,project):
        self.root=project.resolve(strict=True)
        self.raw=safe(self.root/"raw")
        if not self.raw.is_dir():
            raise ValueError("Choose the project containing raw/")
        self.rough=safe(self.root/"rough_cut")
        self.data=safe(self.rough/"_data")
        self.final=safe(self.root/"final")

    def sources(self):
        paths=sorted((p for p in self.raw.iterdir() if not p.name.startswith(".") and not p.is_symlink()
                     and p.suffix.lower() in EXT and p.is_file()),key=key)
        if not paths:
            return []
        if len({p.stem.casefold() for p in paths})!=len(paths):
            raise ValueError("Two sources have the same stem. Resolve the naming collision first.")
        order=safe(self.data/"order.json")
        if order.exists():
            rank=read(order)
            if not isinstance(rank,list) or len(set(rank))!=len(rank) or set(rank)!={p.name for p in paths}:
                raise ValueError("order.json must list every current raw filename exactly once")
            paths.sort(key=lambda p:rank.index(p.name))
        return paths

    def paths(self,p):
        folder=safe(self.data/p.name)
        name=p.name if p.suffix.lower()==".mov" else p.stem+".mov"
        return folder,safe(self.rough/name),safe(self.rough/(p.stem+"_rough cut.srt"))

    def state(self,p):
        d,_,_=self.paths(p)
        path=safe(d/"state.json")
        return read(path) if path.exists() else {}

    def prepared(self,p):
        d,_,_=self.paths(p)
        s=self.state(p)
        return (s.get("version")==RUNTIME and s.get("raw")==fingerprint(p)
                and all(safe(d/f).is_file() for f in ("whisper.json","qwen.json","vad.json","decisions.json")))

    def rendered(self,p):
        if not self.prepared(p):
            return False
        d,mov,srt=self.paths(p)
        s=self.state(p)
        if (not safe(d/"edl.json").is_file() or s.get("edl_sha256")!=digest(d/"edl.json")
                or s.get("decision")!=read(d/"decisions.json")):
            return False
        if s["decision"].get("skip"):
            return True
        return all(q.is_file() and fingerprint(q)==s.get(q.suffix.lower()) for q in (mov,srt))

    def snapshot(self):
        return [[p.name,*fingerprint(p)] for p in self.sources()]

    def stage(self,p):
        if not self.prepared(p):
            return "pending"
        if not self.rendered(p):
            return "review"
        s=self.state(p)
        decision=s["decision"]
        if not decision.get("skip"):
            path=safe(self.paths(p)[0]/"word_check.json")
            if not path.is_file() or s.get("check_sha256")!=digest(path):
                return "unchecked"
            qa=read(path)
            if qa.get("version")!=wordcheck.VERSION or qa.get("edl_sha256")!=s["edl_sha256"]:
                return "unchecked"
            approvals=s.get("word_review",{})
            if qa["issues"] and (approvals.get("check")!=s["check_sha256"]
                    or len(approvals.get("reasons",[]))!=len(qa["issues"])):
                return "word_review"
        if decision.get("pending_review"):
            return "provisional"
        return "skipped" if decision.get("skip") else "ready"

    def status(self):
        for p in self.sources():
            print(self.stage(p),p.name,flush=True)
        if (self.data/"prejoin.json").exists():
            _,data,pending=self.decision_list()
            for i in pending:
                item=data["issues"][i-1]
                print("Pending editorial decision",i,item["file"],item["time"],item["issue"])

    def terms(self,paths):
        sources=language.candidates([self.root/p for p in paths])
        dest=safe(self.data/"term_candidates.json")
        atom(dest,sources)
        print("Review source excerpts and create glossary.json beside",dest)

    def next(self,wait,settle,prompt):
        deadline=time.monotonic()+max(wait,settle+.15)
        idle_until=time.monotonic()+wait
        seen={}
        while True:
            pending=[p for p in self.sources() if not self.prepared(p)]
            for p in pending:
                sig=fingerprint(p)
                if p not in seen or seen[p][0]!=sig:
                    seen[p]=sig,time.monotonic()
                if not sig[0] or time.monotonic()-seen[p][1]<settle or active(p):
                    continue
                d,mov,srt=self.paths(p)
                old=self.state(p)
                if not old and (d.exists() or mov.exists() or srt.exists()):
                    raise ValueError("Existing untracked rough cut. Preserve it before proceeding: "+p.name)
                scratch=self.data/("incoming-"+uuid.uuid4().hex)
                scratch.mkdir(parents=True)
                try:
                    terms=language.glossary(self.data/"glossary.json")
                    recognize(self.data,p,scratch,language.prompt(prompt,terms))
                    if sig!=fingerprint(p) or active(p):
                        raise RuntimeError("Recording changed during analysis. Retry when closed.")
                    atom(scratch/"decisions.json",dict(reviewed=False,remove=[],remove_reasons=[],
                         protect=[],protect_reasons=[],skip=False,pending_review=False,notes=[]))
                    atom(scratch/"state.json",dict(version=RUNTIME,raw=sig))
                    if d.exists():
                        if not old:
                            raise ValueError("Unknown analysis folder")
                        self.archive(p,True)
                    scratch.rename(d)
                finally:
                    if scratch.exists():
                        shutil.rmtree(scratch)
                records.update(self)
                print("Review",d,flush=True)
                return
            now=time.monotonic()
            if not pending and now>=idle_until:
                print("No unprocessed files",flush=True)
                return
            if now>=deadline:
                print("Still recording or empty. Wait for a closed file.",flush=True)
                return
            time.sleep(min(2,settle))

    def archive(self,p,include_data=False):
        d,mov,srt=self.paths(p)
        s=self.state(p)
        for f in (mov,srt):
            if f.exists() and s.get(f.suffix.lower())!=fingerprint(f):
                raise ValueError("Preserving an externally modified file: "+f.name)
        backup=safe(self.data/"_previous")/uuid.uuid4().hex
        backup.mkdir(parents=True)
        for f in (mov,srt):
            if f.exists():
                f.replace(backup/f.name)
        if include_data:
            (backup/"_data").mkdir()
            d.replace(backup/"_data"/d.name)
        elif (d/"edl.json").exists():
            (d/"edl.json").replace(backup/"edl.json")
            atom(backup/"decisions.json",s.get("decision"))
            qa=safe(d/"word_check.json")
            if qa.exists():
                qa.replace(backup/qa.name)
            if s.get("word_review"):
                atom(backup/"word_review.json",s["word_review"])

    def confirm_words(self,p,check_id,reasons):
        if self.stage(p)!="word_review" or active(p):
            raise ValueError("Select a recording with pending word issues")
        d,_,_=self.paths(p)
        s=self.state(p)
        if not check_id or check_id!=s["check_sha256"]:
            raise ValueError("The word check changed. Reopen the current report.")
        qa=read(safe(d/"word_check.json"))
        if len(reasons)!=len(qa["issues"]) or any(not r.strip() for r in reasons):
            raise ValueError("Provide an evidence note per issue in report order")
        s["word_review"]=dict(check=check_id,reasons=reasons)
        atom(safe(d/"state.json"),s)
        records.update(self)
        print("Recorded word review for",p.name)

    def store_check(self,d,s,result):
        if result.get("version")!=wordcheck.VERSION or "issues" not in result:
            raise ValueError("Unexpected verification report")
        if result["frames"]!=read(safe(d/"edl.json"))["frames"]:
            raise ValueError("Verification report is from a different cut")
        target=safe(d/"word_check.json")
        atom(target,dict(result,edl_sha256=s["edl_sha256"]))
        s["check_sha256"]=digest(target)
        s.pop("word_review",None)

    def audit_existing(self,p):
        d,mov,_=self.paths(p)
        s=self.state(p)
        scratch=d/("audit-"+uuid.uuid4().hex)
        scratch.mkdir()
        try:
            with Job(self.data) as job:
                job.room(2_000_000_000+2*mov.stat().st_size)
                for name in ("media.py","timeline.py","remote.py","models.py","wordcheck.py"):
                    job.put(HERE/name,name)
                job.put(mov,"clip.mov")
                for name in ("edl.json","qwen.json","whisper.json","decisions.json"):
                    job.put(safe(d/name),name)
                job.shell("python3 -B media.py audit")
                job.get("word_check.json",scratch/"word_check.json")
            if not self.rendered(p) or self.state(p)!=s or active(p):
                raise ValueError("Source or edit changed during verification")
            report=read(scratch/"word_check.json")
            if report["issues"]:
                return False
            self.store_check(d,s,report)
            atom(safe(d/"state.json"),s)
            return True
        finally:
            shutil.rmtree(scratch)

    def render(self,p):
        if not self.prepared(p) or active(p):
            raise ValueError("Wait for a closed, analyzed recording")
        if self.rendered(p):
            state=self.stage(p)
            if state!="unchecked" or self.audit_existing(p):
                records.update(self)
                print("Reusing",p.name,self.stage(p))
                return
        d,mov,srt=self.paths(p)
        s=self.state(p)
        decision=read(d/"decisions.json")
        if decision.get("reviewed") is not True:
            raise ValueError("Review source timing and retakes before rendering")
        scratch=d/("render-"+uuid.uuid4().hex)
        scratch.mkdir()
        try:
            if decision.get("skip"):
                atom(scratch/"edl.json",dict(frames=0,clips=[],words=[],warnings=[]))
            else:
                with Job(self.data) as job:
                    job.room(2_000_000_000+5*p.stat().st_size)
                    for filename in ("media.py","timeline.py","wordcheck.py","models.py","remote.py"):
                        job.put(HERE/filename,filename)
                    job.put(p,"source.mov")
                    for name in ("vad.json","whisper.json","qwen.json"):
                        job.put(safe(d/name),name)
                    terms=language.glossary(self.data/"glossary.json")
                    hits=language.matches(terms,read(d/"qwen.json"),read(d/"whisper.json"))
                    atom(scratch/"input.json",dict(decision,term_hits=hits))
                    job.put(scratch/"input.json","decisions.json")
                    job.shell("python3 -B media.py render")
                    for name in ("edl.json","clip.mov","clip.srt","word_check.json"):
                        job.get(name,scratch/name)
            if fingerprint(p)!=s["raw"] or active(p) or read(d/"decisions.json")!=decision:
                raise ValueError("Input changed. Repeat review.")
            if mov.exists() or srt.exists() or (d/"edl.json").exists():
                self.archive(p)
            if not decision.get("skip"):
                (scratch/"clip.mov").replace(mov)
                (scratch/"clip.srt").replace(srt)
                s.update({".mov":fingerprint(mov),".srt":fingerprint(srt)})
            (scratch/"edl.json").replace(d/"edl.json")
            s["edl_sha256"]=digest(d/"edl.json")
            s["decision"]=decision
            s.pop("check_sha256",None)
            s.pop("word_review",None)
            if not decision.get("skip"):
                self.store_check(d,s,read(scratch/"word_check.json"))
            atom(d/"state.json",s)
            records.update(self)
            print("Rendered",p.name,self.stage(p),read(d/"edl.json")["warnings"])
        finally:
            shutil.rmtree(scratch)

    def manifest(self):
        paths=self.sources()
        if not paths or not all(self.rendered(p) and not active(p) for p in paths):
            raise ValueError("Missing, changed, open or unreviewed sources. Run status.")
        for p in paths:
            state=self.stage(p)
            if state not in ("ready","skipped"):
                raise ValueError("Unresolved recording: "+p.name+" ("+state+")")
        return [[p.name,self.state(p),fingerprint(self.paths(p)[0]/"edl.json")] for p in paths]

    def decision_list(self):
        path=safe(self.data/"prejoin.json")
        data=read(path) if path.exists() else {"issues":[]}
        if not isinstance(data,dict) or not isinstance(data.get("issues"),list):
            raise ValueError("Expected a prejoin.json object with an issues array")
        pending=[]
        for i,item in enumerate(data["issues"],1):
            if not isinstance(item,dict) or not all(
                    isinstance(item.get(k),str) and item[k].strip()
                    for k in ("file","time","issue","recommendation")):
                raise ValueError(f"Incomplete prejoin issue {i}. Check file, time, issue and recommendation.")
            answer=item.get("user_decision")
            if not isinstance(answer,str) or not answer.strip() or item.get("applied") is not True:
                pending.append(i)
        return path,data,pending

    def prejoin(self,manifest,check_id=None,*,require=False):
        path,data,pending=self.decision_list()
        # The state includes source fingerprints and verified EDL/word-check digests.
        snapshot=[[[name,state] for name,state,_ in manifest],data["issues"]]
        token=hashlib.sha256(json.dumps(snapshot,sort_keys=True).encode()).hexdigest()
        if not require:
            if not path.exists():
                atom(path,data)
            for name,state,_ in manifest:
                decision=state["decision"]
                notes=decision.get("notes",[])
                warnings=read(safe(self.data/name/"edl.json")).get("warnings",[])
                print("Skipped" if decision.get("skip") else "Retained",name)
                for note in [*notes,*warnings]:
                    print("  Review:",note)
            for i,item in enumerate(data["issues"],1):
                print("Pending" if i in pending else "Handled",i,json.dumps(item,ensure_ascii=False))
            print("Decision list",path)
        if pending:
            message="Awaiting user decisions or application for issue(s) "+", ".join(map(str,pending))
            if require or check_id is not None:
                raise ValueError(message+". Run prejoin and ask the user before joining.")
            print(message)
            return
        if require:
            if data.get("reviewed_id")!=token:
                raise ValueError("Missing or stale editorial review. Run prejoin before joining.")
        elif check_id is None:
            print("Editorial review ID",token)
        elif check_id!=token:
            raise ValueError("Inputs or decisions changed. Run prejoin again.")
        else:
            atom(path,dict(data,reviewed_id=token))
            print("Recorded editorial review")
        return token

    def join(self):
        before=self.manifest()
        review_id=self.prejoin(before,require=True)
        recover(self.data)
        records.update(self)
        selected=[self.paths(self.raw/name) for name,state,_ in before if not state["decision"].get("skip")]
        if not selected:
            raise ValueError("No retained sources")
        folder=self.data/("assembly-"+uuid.uuid4().hex)
        folder.mkdir()
        with Job(self.data) as job:
            job.room(3*sum(m.stat().st_size for _,m,_ in selected)+3_000_000_000)
            for filename in ("media.py","timeline.py"):
                job.put(HERE/filename,filename)
            for i,(d,m,s) in enumerate(selected):
                job.put(m,f"{i}.mov")
                job.put(d/"edl.json",f"{i}.json")
            if self.prejoin(self.manifest(),require=True)!=review_id:
                raise ValueError("Editorial decisions changed before joining. Review again.")
            job.shell("python3 -B media.py join "+str(len(selected)))
            for mod in ("calibrate.py","language.py"):
                job.put(HERE/mod,mod)
            run_models(job,self.data,"calibrate")
            for name in ("final.mp4","final.srt","report.json","timing.json"):
                job.get(name,folder/name)
        if self.manifest()!=before:
            raise ValueError("Inputs changed while joining. Review new files.")
        if self.prejoin(before,require=True)!=review_id:
            raise ValueError("Editorial decisions changed while joining. Review again.")
        atom(folder/"manifest.json",before)
        atom(self.data/"assembled.json",dict(folder=folder.name))
        print("Review calibrated captions and run localize for",folder,flush=True)

    def assembly(self):
        folder=read(safe(self.data/"assembled.json"))["folder"]
        if not re.fullmatch("assembly-[0-9a-f]{32}",folder):
            raise ValueError("Invalid assembly")
        d=safe(self.data/folder)
        if self.manifest()!=read(d/"manifest.json"):
            raise ValueError("Project changed after assembly. Recheck delivery.")
        report=read(safe(d/"report.json"))
        timing=read(safe(d/"timing.json"))
        if (timing.get("source")!="final.mp4" or report.get("calibration",{}).get("cues")!=timing["cues"]
                or report["cues"]!=timing["cues"]):
            raise ValueError("Missing calibration. Rejoin the final video.")
        rows=language.parse_srt(safe(d/"final.srt"),report["duration"])
        if len(rows)!=timing["cues"]:
            raise ValueError("Source SRT cue count changed after calibration. Check for missing lines.")
        return d,report,rows

    def localize(self):
        d,report,rows=self.assembly()
        target=safe(d/"translations.json")
        if target.exists():
            old=read(target)["cues"]
            if len(old)!=len(rows) or any(any(t.get(k)!=v for k,v in row.items())
                                         for row,t in zip(rows,old)):
                raise ValueError("Source SRT changed. Preserve translations.json under a new name and regenerate.")
        else:
            atom(target,language.draft(rows))
        print("Review Traditional Chinese and translate English in",target)

    def deliver(self,base):
        if not re.fullmatch(r"\d{8}(?:_v\d+)?",base):
            raise ValueError("Use YYYYMMDD or YYYYMMDD_v2")
        d,report,rows=self.assembly()
        pub=read(safe(d/"publish.json"))
        languages=language.localized(rows,read(safe(d/"translations.json")))
        for code,ext in [("hant","zh-Hant"),("en","en")]:
            path=safe(d/("final."+ext+".srt"))
            language.write_text(path,languages[code])
            translated=language.parse_srt(path,report["duration"])
            if [(r["id"],r["clock"]) for r in translated]!=[(r["id"],r["clock"]) for r in rows]:
                raise ValueError("Subtitle clock mismatch: "+ext)
        md=publication(pub,report["duration"])
        safe(d/"release.md").write_text(md)
        self.final.mkdir(exist_ok=True)
        refs=[(safe(d/f),safe(self.final/(base+ext))) for f,ext in
              [("final.mp4",".mp4"),("final.srt",".srt"),("final.zh-Hant.srt",".zh-Hant.srt"),
               ("final.en.srt",".en.srt"),("release.md",".md")]]
        if any(t.exists() for _,t in refs):
            raise ValueError("Version already exists. Pick the next grouped suffix.")
        for src,dst in refs:
            if not src.is_file() or not src.stat().st_size:
                raise ValueError("Missing delivery file: "+src.name)
        created=[]
        try:
            for src,dst in refs:
                with src.open("rb") as r,dst.open("xb") as w:
                    created.append(dst)
                    shutil.copyfileobj(r,w,1024*1024)
                if src.stat().st_size!=dst.stat().st_size:
                    raise IOError("Incomplete local copy")
        except BaseException:
            for path in created:
                path.unlink(missing_ok=True)
            raise
        print("Local delivery:",self.final/base)


def publication(data,duration):
    title=data["title"].strip()
    desc=data["description"].strip()
    chapters=data["chapters"]
    if not title or "\n" in title or not desc or not chapters:
        raise ValueError("Missing publication text")
    if len(title)>100:
        raise ValueError("Shorten the title to 100 characters or fewer")
    if duration>=30 and len(chapters)<3:
        raise ValueError("Use at least three meaningful chapters for this length")
    if chapters[0][0]!=0:
        raise ValueError("First chapter must start at zero")
    out=["# Title",title]
    thumbnail=data.get("thumbnail","").strip()
    if thumbnail:
        out.extend(["# Thumbnail",thumbnail])
    out.extend(["# Description",desc,"# Chapters"])
    lines=[]
    for i,(t,name) in enumerate(chapters):
        end=chapters[i+1][0] if i+1<len(chapters) else duration
        if type(t) is not int or t<0 or end-t<min(10,duration) or not name.strip() or "\n" in name:
            raise ValueError("Check chapter boundaries and labels")
        ts=f"{t//3600:02d}:{t//60%60:02d}:{t%60:02d}" if t>=3600 else f"{t//60:02d}:{t%60:02d}"
        lines.append(ts+" "+name.strip())
    return "\n\n".join(out+["\n".join(lines)])+"\n"


def main():
    a=argparse.ArgumentParser()
    a.add_argument("command",choices=["status","terms","record","next","render","confirm-words","prejoin","join","localize","deliver","cleanup"])
    a.add_argument("project",type=Path)
    a.add_argument("--file")
    a.add_argument("--check-id")
    a.add_argument("--reason",action="append",default=[])
    a.add_argument("--paper",type=Path,action="append",default=[])
    a.add_argument("--wait",type=int,default=0)
    a.add_argument("--settle",type=int,default=10)
    a.add_argument("--prompt",default="")
    a.add_argument("--base")
    args=a.parse_args()
    session=Session(args.project)
    if args.command=="status":
        session.status()
        return
    session.data.mkdir(parents=True,exist_ok=True)
    with safe(session.data/"session.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if args.command=="terms":
            session.terms(args.paper)
            return
        if args.command=="record":
            records.update(session)
            return
        if args.command=="localize":
            session.localize()
            return
        if args.command=="prejoin":
            session.prejoin(session.manifest(),args.check_id)
            return
        if args.command=="join":
            session.join()
            return
        recover(session.data)
        if args.command=="next":
            session.next(max(0,args.wait),max(5,args.settle),args.prompt)
        if args.command in ("render","confirm-words"):
            matches=[p for p in session.sources() if p.name==args.file]
            if len(matches)!=1:
                raise ValueError("Supply a raw filename exactly as shown by status")
            if args.command=="render":
                session.render(matches[0])
            else:
                session.confirm_words(matches[0],args.check_id,args.reason)
        if args.command=="deliver":
            base=args.base or session.root.name[:8]
            session.deliver(base)


if __name__=="__main__":
    main()
