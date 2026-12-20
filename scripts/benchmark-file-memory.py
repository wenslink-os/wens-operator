"""Compare peak traced Python allocations for isolated verified file operations."""
import argparse
import json
import platform
import statistics
import subprocess
import sys
import tempfile
import tracemalloc
from pathlib import Path


def worker(root, repetitions):
    sys.path.insert(0, str(root.resolve()))
    from operator_core.core import Engine
    from operator_core.filesearch import search
    from operator_core.audit import verify_receipts
    from operator_core.workflow import run_flow

    rows = []
    for _ in range(repetitions):
        with tempfile.TemporaryDirectory(prefix="wens-memory-") as tmp:
            engine = Engine(tmp)
            for i in range(23):
                (engine.files / f"file{i}.txt").write_bytes(b"needle" if i == 0 else b"other")
            receipt = run_flow(engine, "note new.txt: hello", approved=True)
            if receipt["status"] != "verified" or receipt["verification"]["receipt_chain"] != "valid":
                raise RuntimeError("Fixture receipt failed")
            row = {}
            operations = (
                ("search", lambda: search(engine, "needle", content=True)),
                ("audit", lambda: verify_receipts(engine, receipt["receipts"])),
                ("copy", lambda: run_flow(engine, "copy file file0.txt backup.txt", approved=True)),
            )
            for name, operation in operations:
                tracemalloc.start()
                try:
                    result = operation()
                    row[name] = tracemalloc.get_traced_memory()[1]
                finally:
                    tracemalloc.stop()
                if name == "search":
                    valid = result["names"] == ["file0.txt"]
                elif name == "audit":
                    valid = result["files_intact"] and result["receipt_count"] == 1
                else:
                    valid = (result["status"] == "verified" and
                             result["verification"]["receipt_chain"] == "valid" and
                             (engine.files / "backup.txt").read_bytes() == b"needle")
                if not valid:
                    raise RuntimeError(f"Outcome mismatch: {name}")
            rows.append(row)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--repetitions", type=int, default=20)
    parser.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not 1 <= args.repetitions <= 100:
        parser.error("Repetitions must be 1–100")
    if args.worker:
        print(json.dumps(worker(args.worker, args.repetitions)))
        return
    if not all((args.baseline, args.candidate, args.output)):
        parser.error("Provide --baseline, --candidate and --output")
    roots = {"baseline": args.baseline.resolve(), "candidate": args.candidate.resolve()}
    rows = {}
    for name, root in roots.items():
        process = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--worker", str(root),
             "--repetitions", str(args.repetitions)],
            check=True, capture_output=True, text=True, timeout=300,
        )
        rows[name] = json.loads(process.stdout)
    output = {
        "platform": platform.platform(), "python": platform.python_version(),
        "scope": "Peak traced Python allocations, not RSS. Synthetic 23-file fixture; "
                 "actual search, file outcome verification and approved copy. Not a timing benchmark.",
        "rows": rows,
        "median_peak_bytes": {
            name: {operation: statistics.median(row[operation] for row in trials)
                   for operation in trials[0]}
            for name, trials in rows.items()
        },
    }
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(output, handle, indent=2)
    print(json.dumps(output["median_peak_bytes"], indent=2))


if __name__ == "__main__":
    main()
