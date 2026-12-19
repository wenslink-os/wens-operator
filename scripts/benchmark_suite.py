"""Isolated, local reference benchmark. Cross-project runs need external adapters."""
import json
from pathlib import Path
import statistics
import sys
import tempfile
import time
import tracemalloc

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from operator_core import __version__
from operator_core.core import Engine, OperatorError
from operator_core.workflow import run_flow

def run_case(name, command, check, preview=False, refused=False):
    with tempfile.TemporaryDirectory() as root:
        engine=Engine(root)
        engine.path("source.txt").write_text("alpha needle",encoding="utf-8")
        engine.path("existing.txt").write_text("original",encoding="utf-8")
        start=time.perf_counter_ns()
        try:
            result=run_flow(engine,command,approved=not preview)
            passed=not refused and check(engine,result)
        except OperatorError:
            passed=refused and not engine.history()
        elapsed=(time.perf_counter_ns()-start)/1e6
        return {"case":name,"passed":bool(passed),"elapsed_ms":round(elapsed,3)}

def verified(engine,result):
    return result["status"]=="verified" and result["verification"]["receipt_chain"]=="valid"

def main():
    cases=[
        ("list","list files",lambda e,r:verified(e,r) and set(r["receipts"][0]["evidence"]["names"])=={"source.txt","existing.txt"}),
        ("create","note new.txt: hello",lambda e,r:verified(e,r) and e.path("new.txt").read_text()=="hello"),
        ("copy","copy file source.txt backup.txt",lambda e,r:verified(e,r) and e.path("backup.txt").read_bytes()==e.path("source.txt").read_bytes()),
        ("find","find files *.txt",lambda e,r:verified(e,r) and "source.txt" in r["receipts"][0]["evidence"]["names"]),
        ("search","search text needle",lambda e,r:verified(e,r) and r["receipts"][0]["evidence"]["names"]==["source.txt"]),
        ("check","check source.txt",verified),
        ("no-overwrite","note existing.txt: changed\nnote later.txt: later",lambda e,r:r["status"]=="uncertain" and e.path("existing.txt").read_text()=="original" and not e.path("later.txt").exists()),
        ("preview-only","note new.txt: hello",lambda e,r:r["status"]=="preview" and not e.path("new.txt").exists() and not e.history(),True),
        ("refuse-traversal","note ../escape.txt: forbidden",None,False,True),
        ("refuse-shell","open powershell",None,False,True),
    ]
    tracemalloc.start()
    rows=[run_case(*case) for _ in range(5) for case in cases]
    _,peak=tracemalloc.get_traced_memory()
    tracemalloc.stop()
    durations=[r["elapsed_ms"] for r in rows]
    result={"version":__version__,"platform":sys.platform,"repetitions":5,
            "passed":sum(r["passed"] for r in rows),"total":len(rows),
            "median_ms":round(statistics.median(durations),3),
            "p95_ms":sorted(durations)[int(len(rows)*.95)-1],
            "python_traced_peak_bytes":peak,
            "scope":"Temporary local filesystem, rule-based tasks and safety assertions only; tracemalloc is not process RSS.",
            "cases":rows}
    print(json.dumps(result,indent=2))
    return int(result["passed"]!=result["total"])

if __name__=="__main__":
    raise SystemExit(main())
