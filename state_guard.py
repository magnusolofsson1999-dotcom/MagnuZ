"""Protect the append-only research ledgers before publishing a new release."""
import argparse, json, subprocess
from pathlib import Path
from prospective import check_probs, moment

PATHS=("state/prospective-ledger.json","state/benchmark-ledger.json","state/shadow-ledger.json")
MUTABLE={"status","score","settled_utc","reason"}

def transition(old,new,kind):
    if old is not None:
        if {k:v for k,v in old.items() if k!="entries"}!={k:v for k,v in new.items() if k!="entries"}:
            raise ValueError("Ledger metadata changed: "+kind)
        for key,before in old["entries"].items():
            after=new["entries"].get(key)
            if after is None:raise ValueError("Deleted historical record: "+key)
            if kind!="prospective" or before["status"]=="void":
                if before!=after:raise ValueError("Frozen record changed: "+key)
            elif {k:v for k,v in before.items() if k not in MUTABLE}!={k:v for k,v in after.items() if k not in MUTABLE}:
                raise ValueError("Frozen forecast changed: "+key)
    for key,e in new["entries"].items():
        if not moment(e["forecast_utc"])<=moment(e["registered_utc"])<moment(e["kickoff_utc"]):
            raise ValueError("Invalid registration chronology: "+key)
        if kind=="prospective":
            if not check_probs(e["probabilities"]) or e["status"] not in ("pending","settled","void"):
                raise ValueError("Invalid forecast: "+key)
            if e["status"]=="settled":
                s=e.get("score")
                if not isinstance(s,list) or len(s)!=2 or not all(type(x) is int and 0<=x<=30 for x in s) or moment(e["settled_utc"])<=moment(e["kickoff_utc"]):
                    raise ValueError("Invalid settlement: "+key)
            elif "score" in e:raise ValueError("Unexpected score: "+key)
        elif kind=="benchmark":
            if not check_probs(e["probabilities"]) or not check_probs(e["model_probabilities"]):raise ValueError("Invalid benchmark: "+key)
        elif kind=="shadow":
            if not check_probs(e["production"]) or not check_probs(e["shadow"]):raise ValueError("Invalid shadow: "+key)
    return len(new["entries"])

def validate(previous,current):
    counts={}
    for kind in ("prospective","benchmark","shadow"):
        counts[kind]=transition(previous.get(kind),current[kind],kind)
    primary=current["prospective"]["entries"]
    for kind,pfield in (("benchmark","model_probabilities"),("shadow","production")):
        for key,e in current[kind]["entries"].items():
            p=primary.get(key)
            if p is None or any(e[k]!=p[k] for k in ("league","model","forecast_utc","kickoff_utc")) or e[pfield]!=p["probabilities"]:
                raise ValueError("Cross-ledger mismatch: "+key)
            if kind=="shadow":
                b=current["benchmark"]["entries"].get(key)
                if b is None or any(abs(e["shadow"][k]-(.75*p["probabilities"][k]+.25*b["probabilities"][k]))>1e-10 for k in e["shadow"]):
                    raise ValueError("Shadow blend mismatch: "+key)
    return counts

def read_previous(root,path):
    # A missing file at HEAD is allowed only for a newly created ledger.
    p=subprocess.run(["git","ls-tree","HEAD","--",path],cwd=root,check=True,capture_output=True,text=True)
    if not p.stdout.strip():return None
    return json.loads(subprocess.run(["git","show","HEAD:"+path],cwd=root,check=True,capture_output=True,text=True).stdout)

def run(root):
    root=Path(root);previous={};current={}
    for kind,path in zip(("prospective","benchmark","shadow"),PATHS):
        p=root/path
        if not p.is_file() or p.is_symlink():raise ValueError("Missing or unsafe "+path)
        previous[kind]=read_previous(root,path)
        current[kind]=json.loads(p.read_text(encoding="utf-8"))
    counts=validate(previous,current)
    print(json.dumps({"state_integrity":"passed","entries":counts}))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",default=".");a=p.parse_args();run(a.root)
