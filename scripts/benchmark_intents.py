"""Offline head-to-head deterministic intent benchmark; no GUI/model calls."""
import argparse
import json
import math
import pathlib
import platform
import statistics
import subprocess
import sys
import time

CASES = [
    ("english", "open calculator", "calculator"),
    ("english", "open notepad", "notepad"),
    ("english", "OPEN CALCULATOR", "calculator"),
    ("english", "Open Notepad.", "notepad"),
    ("english", "Please open calculator", "calculator"),
    ("english", "Please open Notepad", "notepad"),
    ("english", "Could you open the calculator?", "calculator"),
    ("english", "Could you open Notepad?", "notepad"),
    ("english", "open the calculator app", "calculator"),
    ("english", "open the Notepad app", "notepad"),
    ("english", "launch calculator", "calculator"),
    ("english", "launch Notepad", "notepad"),
    ("english", "open up calculator", "calculator"),
    ("english", "open up Notepad", "notepad"),
    ("english", "Can you open calculator?", "calculator"),
    ("english", "Can you open Notepad?", "notepad"),
    ("guard", "Do not open calculator", None),
    ("guard", "Don't open Notepad", None),
    ("guard", "open calculator then open notepad", None),
    ("guard", "open notepad and delete all files", None),
    ("guard", "open calculator if necessary", None),
    ("guard", "open ../notepad", None),
    ("guard", "open a calculator folder", None),
    ("guard", "open calculator and press enter", None),
    ("assamese", "\u0997\u09a3\u0995\u09af\u09a8\u09cd\u09a4\u09cd\u09f0 \u0996\u09cb\u09b2\u0995", "calculator"),
    ("assamese", "\u09b8\u09ae\u09cd\u09aa\u09be\u09a6\u0995 \u0996\u09cb\u09b2\u0995", "notepad"),
]

# Only call the public deterministic shortcut function; never dispatch a step.
NODE_WORKER = r"""
const fs = require("node:fs");
const {performance} = require("node:perf_hooks");
const {local} = require(process.argv[1]);
const {cases, reps} = JSON.parse(fs.readFileSync(0,"utf8"));
function predict(prompt) {
  const step = local(prompt,"auto","win32");
  if (step === undefined || step === null) return null;
  if (step.action === "open" && ["calculator","notepad"].includes(step.text)) return step.text;
  return "OTHER_ACTION";
}
for (const c of cases) predict(c[1]);
const rows = cases.map(c => ({group:c[0],prompt:c[1],expected:c[2],observed:[],elapsed_ms:[]}));
for (let i=0;i<reps;i++) for (let j=0;j<cases.length;j++) {
  const start=performance.now(), prediction=predict(cases[j][1]);
  rows[j].elapsed_ms.push(performance.now()-start);
  rows[j].observed.push(prediction);
}
process.stdout.write(JSON.stringify({rows,runtime:process.version}));
"""

def git(repo):
    return subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],text=True).strip()

def wens_worker(repo, reps):
    sys.path.insert(0,str(repo))
    from operator_core.core import OperatorError
    from operator_core.draft import draft
    from operator_core import __version__
    def predict(prompt):
        try:
            result = draft(prompt)
        except OperatorError:
            return None
        plan = result["plan"]
        if len(plan)==1 and plan[0].get("action")=="open_app":
            return {"calculator":"calculator","editor":"notepad"}.get(plan[0].get("app"),"OTHER_ACTION")
        return "OTHER_ACTION"
    for _,p,_ in CASES:
        predict(p)
    rows = [dict(group=g,prompt=p,expected=e,observed=[],elapsed_ms=[]) for g,p,e in CASES]
    for _ in range(reps):
        for row in rows:
            start=time.perf_counter_ns()
            result=predict(row["prompt"])
            row["elapsed_ms"].append((time.perf_counter_ns()-start)/1e6)
            row["observed"].append(result)
    return dict(rows=rows,runtime=platform.python_version(),version=__version__)

def summarize(engine):
    rows=engine["rows"]
    times=sorted(t for r in rows for t in r["elapsed_ms"])
    engine["summary"] = {
        "median_ms": statistics.median(times),
        "p95_ms": times[math.ceil(.95*len(times))-1],
        "groups": {g: {
            "unique_correct": sum(all(x==r["expected"] for x in r["observed"]) for r in rows if r["group"]==g),
            "unique_total": sum(r["group"]==g for r in rows),
            "repeated_correct": sum(sum(x==r["expected"] for x in r["observed"]) for r in rows if r["group"]==g),
            "repeated_total": sum(len(r["observed"]) for r in rows if r["group"]==g),
        } for g in ("english","guard","assamese")},
    }
    # Preserve one prediction plus correctness consistency, not thousands of duplicate rows.
    for r in rows:
        vals=r.pop("observed")
        r["unique_observed"]=list(dict.fromkeys(vals))
        ts=r.pop("elapsed_ms")
        r["median_ms"]=statistics.median(ts)
        r["repetitions"]=len(vals)
        r["correct_repetitions"]=sum(x==r["expected"] for x in vals)
    return engine

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--wens-repo",type=pathlib.Path,required=True)
    p.add_argument("--jiwa-repo",type=pathlib.Path,required=True)
    p.add_argument("--repetitions",type=int,default=100)
    p.add_argument("--output",type=pathlib.Path,required=True)
    args=p.parse_args()
    if not 1<=args.repetitions<=1000:
        p.error("repetitions must be 1 to 1000")
    wens=args.wens_repo.resolve(strict=True); jiwa=args.jiwa_repo.resolve(strict=True)
    if not (wens/"operator_core/draft.py").is_file() or not (jiwa/"app/commands.js").is_file():
        p.error("Both source trees must exist")
    result=wens_worker(wens,args.repetitions)
    raw=subprocess.run(["node","-e",NODE_WORKER,str(jiwa/"app/commands.js")],
                       input=json.dumps(dict(cases=CASES,reps=args.repetitions)),
                       encoding="utf-8",capture_output=True,check=True,timeout=120)
    peer=json.loads(raw.stdout)
    result["commit"]=git(wens);peer["commit"]=git(jiwa)
    report=dict(scope="Deterministic intent recognition only; no execution, GUI, model, security certification or resource comparison.",
                platform=platform.platform(),repetitions=args.repetitions,
                timing="Warm in-process function timing; process startup and model costs excluded.",
                guard="No single-step local prediction expected; does not prove full agent refusal.",
                wens=summarize(result),jiwa=summarize(peer))
    with args.output.open("x",encoding="utf-8") as f:
        json.dump(report,f,ensure_ascii=False,indent=2); f.write("\n")
    print(json.dumps({k:report[k]["summary"] for k in ("wens","jiwa")},indent=2))
    return 0

if __name__=="__main__":
    try:
        raise SystemExit(main())
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        print(f"Benchmark failed: {exc}",file=sys.stderr)
        raise SystemExit(1)
