"""Compare validated receipt-tail lookup after one append to 100 valid receipts."""
import argparse
import json
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def worker(root, repetitions):
    sys.path.insert(0, str(root.resolve()))
    from operator_core.core import Engine, canonical, digest

    fixture = []
    prev = "0" * 64
    for index in range(101):
        row = {"run": "fixture", "time_ns": index, "action": "list_files",
               "status": "verified", "evidence": {"names": []}, "prev": prev}
        row["hash"] = digest(canonical(row))
        prev = row["hash"]
        fixture.append(json.dumps(row, sort_keys=True) + "\n")
    timings = []
    for index in range(-1, repetitions):
        with tempfile.TemporaryDirectory(prefix="wens-tail-") as tmp:
            engine = Engine(tmp)
            engine.audit.write_text("".join(fixture[:-1]), encoding="utf-8")
            if len(engine.history()) != 100:
                raise RuntimeError("Invalid history fixture")
            with engine.audit.open("a", encoding="utf-8") as handle:
                handle.write(fixture[-1])
            start = time.perf_counter_ns()
            actual = engine._receipt_tail()
            elapsed = time.perf_counter_ns() - start
            rows = engine.history()
            if actual != prev or len(rows) != 101 or rows[-1]["hash"] != prev:
                raise RuntimeError("Receipt-tail verification failed")
            if index >= 0:
                timings.append(elapsed / 1e6)
    return timings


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
    rows = {name: [] for name in roots}
    for order in (list(roots), list(reversed(roots)), list(roots)):
        for name in order:
            result = subprocess.run(
                [sys.executable, str(Path(__file__).resolve()), "--worker", str(roots[name]),
                 "--repetitions", str(args.repetitions)],
                check=True, capture_output=True, text=True, timeout=300,
            )
            rows[name].extend(json.loads(result.stdout))
    summary = {name: {"trials": len(values), "verified": len(values),
                      "median_ms": statistics.median(values)} for name, values in rows.items()}
    summary["wall_reduction_pct"] = 100 * (1 - summary["candidate"]["median_ms"] / summary["baseline"]["median_ms"])
    output = {"platform": platform.platform(), "python": platform.python_version(),
              "scope": "Tail lookup only after one valid append to 100 previously verified receipts. "
                       "Fixture and complete independent re-verification outside timing.",
              "rows_ms": rows, "summary": summary}
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(output, handle, indent=2)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
