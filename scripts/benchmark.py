"""Repeatable planning-only benchmark; no performance claim for desktop or models."""
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from operator_core import __version__
from operator_core.core import Engine
from operator_core.reasoning import plan_request

def main():
    requests = ("list files", "open calculator then calculate 8*9 then list files",
                "note demo.txt: sample\ncopy file demo.txt backup.txt\ncheck backup.txt")
    with tempfile.TemporaryDirectory() as root:
        engine=Engine(root)
        times=[]
        for _ in range(100):
            for request in requests:
                start=time.perf_counter_ns()
                result=plan_request(engine,request)
                assert not result["side_effects"] and result["approval_required"]
                times.append((time.perf_counter_ns()-start)/1e6)
        assert not list(engine.files.iterdir()) and not engine.history()
        print(json.dumps({"version":__version__,"samples":len(times),
            "median_ms":round(statistics.median(times),3),
            "p95_ms":round(sorted(times)[int(len(times)*0.95)-1],3),
            "scope":"Rules, plan validation and workspace preflight only; no model or input dispatch."},indent=2))

if __name__=="__main__":
    main()
