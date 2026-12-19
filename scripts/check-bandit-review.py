"""Fail closed on any unreviewed Bandit finding, scan error or changed reviewed file."""
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def key(item):
    return (item["file"], item["line"], item["test"], item["severity"])

def main():
    if len(sys.argv) != 2:
        raise ValueError("Expected Bandit JSON report path")
    baseline = json.loads((ROOT / "docs/BANDIT_REVIEW_1110.json").read_text(encoding="utf-8"))
    report = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    if report["errors"] or not report["metrics"] or report["metrics"]["_totals"]["loc"] <= 0:
        raise ValueError("Static scan failed or produced no code metrics")
    for name, expected in baseline["files"].items():
        actual = hashlib.sha256((ROOT / name).read_text(encoding="utf-8").encode()).hexdigest()
        if actual != expected:
            raise ValueError(f"Reviewed source changed: {name}; reassessment required")
        if name not in {n.replace("\\", "/") for n in report["metrics"]}:
            raise ValueError(f"Reviewed source missing from scan: {name}")
    actual = Counter(key({"file": r["filename"].replace("\\", "/"), "line": r["line_number"],
                          "test": r["test_id"], "severity": r["issue_severity"]})
                     for r in report["results"])
    expected = Counter(key(r) for r in baseline["findings"])
    if any(r[3] != "LOW" for r in actual) or actual != expected:
        raise ValueError(f"Static findings changed; new={list((actual-expected).elements())}, "
                         f"missing={list((expected-actual).elements())}")
    print(f"Reviewed static findings: {sum(actual.values())}; unreviewed: 0. Raw report retained.")

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Security gate failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
