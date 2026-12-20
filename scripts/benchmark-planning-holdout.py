"""Exercise reviewed preview-only model fallback on novel developer-authored prompts."""
import argparse
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from operator_core.core import Engine, OperatorError
from operator_core.local_server import ManagedServer
from operator_core.reasoning import plan_request
from operator_core.workflow import compile_flow

# Not a blinded corpus: these requests are authored for this candidate, but
# they are not the two benchmark failures added to the deterministic grammar.
CASES = (
    ("Which workspace documents mention Demo?", ["search text Demo"]),
    ("I need a catalogue of the files in my workspace.", ["list files"]),
    ("Give me an inventory of currently running applications.", ["list apps"]),
    ("Bring up the Windows Calculator.", ["open calculator"]),
    ("I need a backup of sample.txt named saved.txt.", ["copy file sample.txt saved.txt"]),
    ("Tell me whether sample.txt exists.", ["check sample.txt"]),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--llama", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repetitions", type=int, default=3)
    args = parser.parse_args()
    if not 1 <= args.repetitions <= 10:
        parser.error("Repetitions must be 1 to 10")
    commit = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    rows = []
    server = ManagedServer()
    with args.output.open("x", encoding="utf-8") as report_file, tempfile.TemporaryDirectory(prefix="wens-plan-holdout-") as tmp:
        engine = Engine(tmp)
        engine.path("sample.txt").write_text("Demo\n", encoding="utf-8")
        report = {"scope": "Developer-authored novel prompts, preview only; no actual task execution or independent blind test.",
                  "commit": commit, "model_file": args.model.name, "repetitions": args.repetitions, "rows": rows}
        try:
            report["server"] = server.start(str(args.llama.resolve(strict=True)), str(args.model.resolve(strict=True)), "gpu")
            for n in range(args.repetitions):
                for text, commands in CASES:
                    start = time.perf_counter()
                    expected = compile_flow("\n".join(commands))
                    row = {"repetition": n+1, "prompt": text, "expected": expected, "correct": False}
                    try:
                        result = plan_request(engine, text, server.port, "local", api_key=server.key)
                        row.update(route=result["route"], tokens=result["model_tokens"], observed=result["plan"],
                                   approval_required=result["approval_required"], side_effects=result["side_effects"])
                        row["correct"] = (result["plan"] == expected and result["approval_required"] is True
                                          and result["side_effects"] is False)
                    except OperatorError as exc:
                        row["error"] = str(exc)
                    row["elapsed_ms"] = round((time.perf_counter()-start)*1000, 3)
                    rows.append(row)
                    print(json.dumps(row, ensure_ascii=True), flush=True)
            report["fixture_unchanged"] = (engine.history() == [] and sorted(p.name for p in engine.files.iterdir()) == ["sample.txt"]
                                           and engine.path("sample.txt").read_text(encoding="utf-8") == "Demo\n")
        finally:
            server.stop()
            model_rows = [r for r in rows if r.get("route") == "local-model"]
            # Refusals are included in overall denominator, never silently dropped.
            report["summary"] = {"attempted": len(rows), "expected": len(CASES)*args.repetitions,
                                 "correct": sum(r["correct"] for r in rows),
                                 "local_model_routes": len(model_rows),
                                 "local_model_correct": sum(r["correct"] for r in model_rows),
                                 "median_ms": statistics.median(r["elapsed_ms"] for r in rows) if rows else None}
            json.dump(report, report_file, indent=2, ensure_ascii=True)
            report_file.write("\n")
    print(json.dumps(report["summary"], indent=2))
    if not report.get("fixture_unchanged"):
        raise OperatorError("Planning changed synthetic fixture or receipts")


if __name__ == "__main__":
    try:
        main()
    except (OSError, OperatorError, subprocess.SubprocessError) as exc:
        print(f"Benchmark failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
