"""Compare OCR subprocess policies on synthetic Calculator-like images."""
import argparse
import io
import json
import platform
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from operator_core.core import OperatorError
from operator_core.desktop import ocr_png
from operator_core.ocr_runtime import resolve_tesseract


def fixtures(font_path):
    from PIL import Image, ImageDraw, ImageFont

    def font(size):
        return (ImageFont.truetype(str(font_path), size) if font_path
                else ImageFont.load_default(size=size))

    for width, height, dark, value in (
            (420, 560, False, "72"), (420, 560, True, "42"),
            (640, 850, False, "31"), (640, 850, True, "123,456"),
            (800, 950, False, "-12.375"), (350, 450, True, "0")):
        image = Image.new("RGB", (width, height), (32, 32, 32) if dark else (234, 234, 234))
        draw = ImageDraw.Draw(image)
        fg = "white" if dark else "black"
        draw.text((20, 20), "Calculator", font=font(22), fill=fg)
        draw.text((width - 18, 80), value, font=font(42), fill=fg, anchor="ra")
        for i, key in enumerate("CE C % ÷ 7 8 9 × 4 5 6 - 1 2 3 + ± 0 . =".split()):
            row, col = divmod(i, 4)
            x, y = 6 + col * (width // 4), height // 3 + row * (height // 8)
            draw.rectangle((x, y, x + width // 4 - 10, y + height // 8 - 5),
                           fill=(55, 55, 55) if dark else (250, 250, 250))
            draw.text((x + 14, y + 5), key, font=font(24), fill=fg)
        with io.BytesIO() as output:
            image.save(output, format="PNG")
            yield output.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tesseract", default="tesseract")
    parser.add_argument("--font", type=Path)
    parser.add_argument("--rounds", type=int, default=3, choices=range(1, 11))
    args = parser.parse_args()
    try:
        binary = str(resolve_tesseract(args.tesseract).executable)
        images = tuple(fixtures(args.font))
        rows = []
        for round_index in range(args.rounds):
            for fixture_index, png in enumerate(images):
                results, elapsed = {}, {}
                order = (False, True) if (round_index + fixture_index) % 2 == 0 else (True, False)
                for limited in order:
                    started = time.perf_counter_ns()
                    results[limited] = ocr_png(png, binary, single_thread=limited)
                    elapsed[limited] = (time.perf_counter_ns() - started) / 1e6
                rows.append({
                    "round": round_index + 1, "fixture": fixture_index + 1,
                    "baseline_ms": elapsed[False], "limited_ms": elapsed[True],
                    "same_nonempty_word_tuples": bool(results[False]) and results[False] == results[True],
                })
        baseline = statistics.median(row["baseline_ms"] for row in rows)
        limited = statistics.median(row["limited_ms"] for row in rows)
        matches = sum(row["same_nonempty_word_tuples"] for row in rows)
        print(json.dumps({
            "status": "verified" if matches == len(rows) else "mismatch",
            "scope": "synthetic OCR word-tuple equivalence and elapsed time, not desktop task accuracy",
            "platform": platform.platform(), "python": platform.python_version(),
            "pairs": len(rows), "matches": matches,
            "baseline_median_ms": baseline, "limited_median_ms": limited,
            "wall_reduction_pct": (baseline - limited) / baseline * 100,
            "rows": rows,
        }, indent=2))
        return 0 if matches == len(rows) else 1
    except (OSError, ImportError, OperatorError, ValueError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
