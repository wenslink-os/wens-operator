"""Exercise reviewed preview-only model fallback on novel developer-authored prompts."""
import argparse
import hashlib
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

# Frozen developer-authored corpus from the previous Windows benchmark.
REGRESSION_CASES = (
    ("Which workspace documents mention Demo?", ["search text Demo"]),
    ("I need a catalogue of the files in my workspace.", ["list files"]),
    ("Give me an inventory of currently running applications.", ["list apps"]),
    ("Bring up the Windows Calculator.", ["open calculator"]),
    ("I need a backup of sample.txt named saved.txt.", ["copy file sample.txt saved.txt"]),
    ("Tell me whether sample.txt exists.", ["check sample.txt"]),
)


# New developer-authored prompts are separate from the frozen retest.
# Four exercise the restricted contract and four leave the general fallback.
FRESH_CASES = (
    ("Which of my workspace files contain Invoice-42?", ["search text Invoice-42"]),
    ('Which workspace documents reference "Quarterly Review"?', ["search text Quarterly Review"]),
    ("Does Summary.CSV exist in the workspace?", ["check Summary.CSV"]),
    ("Is the file ReadMe.md present in my workspace?", ["check ReadMe.md"]),
    ("Get me the names of the programs installed on this computer.", ["list installed apps"]),
    ("I would like a copy of sample.txt called archive.txt.", ["copy file sample.txt archive.txt"]),
    ("Bring up the Windows text editor.", ["open editor"]),
    ("Make a text note called memo.txt with the contents Approved.", ["note memo.txt: Approved"]),
)


def summarize(rows, count):
    model_rows = [r for r in rows if r.get("route") == "local-model"]
    contract_rows = [r for r in rows if r.get("intent_contract")]
    return {"attempted": len(rows), "expected": count,
            "correct": sum(r["correct"] for r in rows),
            "local_model_previews": len(model_rows),
            "local_model_correct": sum(r["correct"] for r in model_rows),
            "contract_previews": len(contract_rows),
            "contract_correct": sum(r["correct"] for r in contract_rows),
            "median_ms": statistics.median(r["elapsed_ms"] for r in rows) if rows else None,
            "tokens_reported": sum(r["tokens"] for r in rows if type(r.get("tokens")) is int),
            "token_counts_known": sum(type(r.get("tokens")) is int for r in rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--llama", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--suite", choices=("regression", "fresh", "both"), default="both")
    args = parser.parse_args()
    if not 1 <= args.repetitions <= 10:
        parser.error("Repetitions must be 1 to 10")
    commit = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    suites = {"regression": REGRESSION_CASES, "fresh": FRESH_CASES}
    if args.suite != "both":
        suites = {args.suite: suites[args.suite]}
    def sha(path):
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()
    rows = []
    server = ManagedServer()
    with args.output.open("x", encoding="utf-8") as report_file, tempfile.TemporaryDirectory(prefix="wens-plan-holdout-") as tmp:
        engine = Engine(tmp)
        engine.path("sample.txt").write_text("Demo\n", encoding="utf-8")
        report = {"scope": "Separate frozen regression and developer-authored fresh prompts; preview only, no independent blind test.",
                  "commit": commit, "model_file": args.model.name, "model_sha256": sha(args.model),
                  "llama_sha256": sha(args.llama), "repetitions": args.repetitions, "rows": rows}
        try:
            report["server"] = server.start(str(args.llama.resolve(strict=True)), str(args.model.resolve(strict=True)), "gpu")
            for n in range(args.repetitions):
                for suite, cases in suites.items():
                    for text, commands in cases:
                        start = time.perf_counter()
                        expected = compile_flow("\n".join(commands))
                        row = {"suite": suite, "repetition": n+1, "prompt": text, "expected": expected, "correct": False}
                        try:
                            result = plan_request(engine, text, server.port, "local", api_key=server.key)
                            row.update(route=result["route"], tokens=result["model_tokens"], observed=result["plan"],
                                       approval_required=result["approval_required"], side_effects=result["side_effects"],
                                       intent_contract=result.get("intent_contract"))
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
            # Refusals and errors remain in the denominator; a preview route is not
            # proof of every attempted model call or a count of rejected candidates.
            report["summary"] = {name: summarize([r for r in rows if r["suite"] == name], len(cases)*args.repetitions)
                                 for name, cases in suites.items()}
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
