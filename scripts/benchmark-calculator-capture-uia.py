"""Paired lossless PNG encoding and optional read-only Windows UIA benchmark."""
import argparse
from collections import Counter
import io
import json
import platform
from pathlib import Path
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from operator_core.core import OperatorError
from operator_core.desktop import WindowsBackend, encode_capture_png, ocr_png
from operator_core.native import query_calculator
from operator_core.ocr_runtime import resolve_tesseract


def fixtures():
    from PIL import Image, ImageDraw, ImageFont
    for width, height, dark, value in (
            (420, 560, False, "72"), (420, 560, True, "42"),
            (640, 850, False, "31"), (640, 850, True, "123,456"),
            (800, 950, False, "-12.375"), (350, 450, True, "0")):
        image = Image.new("RGB", (width, height), (32, 32, 32) if dark else (234, 234, 234))
        draw = ImageDraw.Draw(image)
        fg = "white" if dark else "black"
        draw.text((20, 20), "Calculator", font=ImageFont.load_default(size=22), fill=fg)
        draw.text((width - 18, 80), value, font=ImageFont.load_default(size=42), fill=fg, anchor="ra")
        for i, key in enumerate("CE C % ÷ 7 8 9 × 4 5 6 - 1 2 3 + ± 0 . =".split()):
            row, col = divmod(i, 4)
            x, y = 6 + col * (width // 4), height // 3 + row * (height // 8)
            draw.rectangle((x, y, x + width // 4 - 10, y + height // 8 - 5),
                           fill=(55, 55, 55) if dark else (250, 250, 250))
            draw.text((x + 14, y + 5), key, font=ImageFont.load_default(size=24), fill=fg)
        yield image


def summary(rows, match_key):
    baseline = statistics.median(row["baseline_ms"] for row in rows)
    candidate = statistics.median(row["candidate_ms"] for row in rows)
    matches = sum(row[match_key] for row in rows)
    return {
        "status": "verified" if matches == len(rows) else "mismatch",
        "pairs": len(rows), "matches": matches,
        "baseline_median_ms": baseline, "candidate_median_ms": candidate,
        "wall_reduction_pct": (baseline - candidate) / baseline * 100 if baseline else None,
        "rows": rows,
    }


def capture_benchmark(rounds, binary):
    from PIL import Image
    rows = []
    ocr_matches = 0
    images = tuple(fixtures())
    for index, picture in enumerate(images):
        a = encode_capture_png(picture)
        b = encode_capture_png(picture, calculator_fast=True)
        before = ocr_png(a, binary, single_thread=True)
        after = ocr_png(b, binary, single_thread=True)
        ocr_matches += bool(before) and before == after
        pixels = picture.tobytes()
        for repetition in range(rounds):
            result, elapsed = {}, {}
            order = (False, True) if (index + repetition) % 2 == 0 else (True, False)
            for fast in order:
                started = time.perf_counter_ns()
                result[fast] = encode_capture_png(picture, calculator_fast=fast)
                elapsed[fast] = (time.perf_counter_ns() - started) / 1e6
            exact = True
            for data in result.values():
                with Image.open(io.BytesIO(data)) as decoded:
                    exact &= (decoded.format == "PNG" and decoded.mode == picture.mode
                              and decoded.size == picture.size and decoded.tobytes() == pixels)
            rows.append({"fixture": index + 1, "round": repetition + 1,
                         "baseline_ms": elapsed[False], "candidate_ms": elapsed[True],
                         "baseline_bytes": len(result[False]), "candidate_bytes": len(result[True]),
                         "identical_full_pixels": exact})
    report = summary(rows, "identical_full_pixels")
    report.update(ocr_pairs=len(images), ocr_matches=ocr_matches)
    if ocr_matches != len(images):
        report["status"] = "mismatch"
    return report


def owned_state(state):
    expected = Counter("0123456789+-*/=C")
    if (state.status != "observed" or state.display is None or state.display_box is None
            or Counter(button.digit for button in state.buttons) != expected):
        raise OperatorError("Exact Standard Calculator controls/display not observed.")
    # Order is not an input decision; preserve every control, its coordinates,
    # its PID and automation ID, including duplicate detection above.
    return (state.display, state.display_box,
            tuple(sorted((b.digit, b.automation_id, b.box, b.pid) for b in state.buttons)))


def uia_benchmark(rounds):
    if sys.platform != "win32":
        raise OperatorError("Live UIA benchmark requires Windows.")
    backend = WindowsBackend("Calculator")
    print("Open exactly one Standard Calculator, focus it within 15 seconds, then leave it untouched.", file=sys.stderr, flush=True)
    time.sleep(15)
    selected = backend.find_calculator()
    window = backend.current()
    if selected != window or backend.identify(window.handle, authenticate=True) != window:
        raise OperatorError("Exact authenticated Calculator foreground not verified.")
    rows = []
    for index in range(rounds):
        states, elapsed = {}, {}
        order = (False, True) if index % 2 == 0 else (True, False)
        for prefilter in order:
            if backend.current() != window:
                raise OperatorError("Foreground changed; read-only benchmark stopped.")
            start = time.perf_counter_ns()
            state = query_calculator(window, process_prefilter=prefilter)
            elapsed[prefilter] = (time.perf_counter_ns() - start) / 1e6
            if backend.current() != window:
                raise OperatorError("Foreground changed; read-only benchmark stopped.")
            states[prefilter] = owned_state(state)
        equal = states[False] == states[True]
        rows.append({"round": index + 1, "baseline_ms": elapsed[False],
                     "candidate_ms": elapsed[True], "identical_owned_state": equal})
        if not equal:
            break
    return summary(rows, "identical_owned_state")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=10, choices=range(1, 31))
    parser.add_argument("--uia", action="store_true")
    parser.add_argument("--tesseract", default="tesseract")
    args = parser.parse_args()
    report = {"scope": "synthetic PNG encoding and OCR equivalence; optional live read-only UIA queries; no input dispatched",
              "platform": platform.platform(), "python": platform.python_version()}
    try:
        binary = str(resolve_tesseract(args.tesseract).executable)
        report["capture"] = capture_benchmark(args.rounds, binary)
        if args.uia and report["capture"]["status"] == "verified":
            report["uia"] = uia_benchmark(args.rounds)
        ok = report["capture"]["status"] == "verified" and (
            not args.uia or report.get("uia", {}).get("status") == "verified")
        report["status"] = "verified" if ok else "mismatch"
    except (OSError, ImportError, OperatorError, ValueError) as exc:
        report.update(status="failed", error=str(exc))
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "verified" else 1


if __name__ == "__main__":
    raise SystemExit(main())
