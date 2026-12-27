"""Small, deterministic Calculator plans. No code evaluation or model calls."""
import re
import sys
import time
import uuid
from decimal import Decimal
from fractions import Fraction

from .core import OperatorError
from .desktop import WindowsBackend, input_allowed, sha
from .native import is_calculator
from .locales import arithmetic_alias

DIGITS = "zero one two three four five six seven eight nine".split()
TEENS = "ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
NUMBER_WORDS = DIGITS + TEENS + TENS + ["hundred", "and"]
OPERATORS = {"plus": "+", "minus": "-", "times": "*", "multiplied by": "*",
             "divided by": "/"}
GRAMMAR = NUMBER_WORDS + ["calculate", "what is", "plus", "minus", "times", "divided by",
                    "open calculator", "open editor", "list files", "[unk]"]


def _under_hundred(words):
    if len(words) == 1:
        word = words[0]
        if word in DIGITS:
            return DIGITS.index(word)
        if word in TEENS:
            return 10 + TEENS.index(word)
        if word in TENS:
            return 20 + 10 * TENS.index(word)
    if len(words) == 2 and words[0] in TENS and words[1] in DIGITS[1:]:
        return 20 + 10 * TENS.index(words[0]) + DIGITS.index(words[1])
    raise OperatorError("Use an integer from zero to nine hundred ninety-nine.")


def _operand(text):
    if re.fullmatch(r"0|[1-9][0-9]{0,2}", text):
        return int(text)
    words = text.split()
    if len(words) >= 2 and words[0] in DIGITS[1:] and words[1] == "hundred":
        base = DIGITS.index(words[0]) * 100
        rest = words[2:]
        if not rest:
            return base
        if rest[0] == "and":
            rest = rest[1:]
        tail = _under_hundred(rest)
        if tail:
            return base + tail
        raise OperatorError("Invalid English number.")
    return _under_hundred(words)


def plan_task(command):
    if len(command) > 160:
        raise OperatorError("Command too long.")
    text = " ".join(command.casefold().split()).removesuffix("?")
    text = arithmetic_alias(text).translate(str.maketrans("×÷−", "*/-"))
    text = re.sub(r"^(?:calculate|what is|compute) ", "", text)
    for word, symbol in OPERATORS.items():
        text = text.replace(" " + word + " ", symbol)
    # Recognize conventional tens-unit hyphenation only; preserve subtraction elsewhere.
    text = re.sub(r"\b(" + "|".join(TENS) + r")-(" + "|".join(DIGITS[1:]) + r")\b", r"\1 \2", text)
    match = re.fullmatch(r"([a-z0-9 ]+)\s*([+*/-])\s*([a-z0-9 ]+)", text)
    if not match:
        raise OperatorError("Use two integers (0 to 999), e.g. calculate eighty four divided by seven.")
    a, op, b = _operand(match[1].strip()), match[2], _operand(match[3].strip())
    left, right = str(a), str(b)
    if op == "/" and not b:
        raise OperatorError("Cannot divide by zero.")
    value = Fraction(a, b) if op == "/" else Fraction({"+": a+b, "-": a-b, "*": a*b}[op])
    if 1000000 % value.denominator:
        raise OperatorError("Result must be exact within six decimal places.")
    answer = format(Decimal(value.numerator) / value.denominator, "f")
    keys = left + op + right + "="
    displays = [left[:i+1] for i in range(len(left))] + [left]
    displays += [right[:i+1] for i in range(len(right))] + [answer]
    return {"expression": keys[:-1], "answer": answer,
            "steps": [{"key": k, "display": d} for k, d in zip(keys, displays)]}


def screen(frame):
    """Only corroborate a result with OCR inside the result rectangle."""
    value = frame.native.display
    if frame.native.status != "observed" or value is None:
        raise OperatorError("Native Calculator display unavailable.")
    box = frame.native.display_box
    if box:
        matched = False
        for word in frame.words:
            x, y, r, b = word.box
            if box[0] <= x < r <= box[2] and box[1] <= y < b <= box[3]:
                token = word.text.replace("−", "-")
                if re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", token):
                    if token != value:
                        raise OperatorError("OCR and UIA displays disagree.")
                    matched = True
        if matched:
            return value, "uia+ocr"
    return value, "uia"


def target(frame, key):
    buttons = [b for b in frame.native.buttons if b.digit == key]
    if len(buttons) != 1:
        raise OperatorError("Missing or ambiguous Calculator control.")
    return buttons[0].box


def perform_task(backend, plan, sleep=time.sleep, *, checkpoint=lambda: None, progress=lambda msg: None, expected_window=None, initial_frame=None, early_changed_display=False):
    rows = []
    expected = "0"
    window = None
    # A workflow's freshly verified clear frame, and then each freshly verified
    # post-input frame, can serve as the first stability sample for the next key.
    # The second sample is ALWAYS a new capture plus UIA/OCR observation.
    reuse = initial_frame is not None
    prior = initial_frame
    report = {"steps": rows, "retry": False, "plan_sha256": sha(plan["expression"]),
              "fresh_observations": 0, "reused_prior_samples": 0,
              "post_input_wait_requested_ms": 0, "post_input_observations": 0}

    def observe():
        report["fresh_observations"] += 1
        return backend.observe()
    try:
        for index, step in enumerate(plan["steps"], 1):
            row = {"index": index, "status": "blocked", "relocations": 0}
            rows.append(row)
            previous = None
            for attempt in range(3):
                checkpoint()
                if attempt == 0 and prior is not None:
                    frame, prior = prior, None
                    report["reused_prior_samples"] += 1
                else:
                    frame = observe()
                if window is None:
                    if expected_window is not None and frame.window!=expected_window:
                        raise OperatorError("Prepared Calculator changed.")
                    window = frame.window
                    if not input_allowed(window) or not is_calculator(window):
                        raise OperatorError("Calculator only.")
                    for key in set(s["key"] for s in plan["steps"]):
                        target(frame, key)
                if frame.window != window:
                    raise OperatorError("Window changed.")
                if screen(frame)[0] != expected:
                    raise OperatorError("Unexpected display. Clear Calculator manually before a new task.")
                box = target(frame, step["key"])
                if previous == box:
                    break
                previous = box
                row["relocations"] = attempt
            else:
                raise OperatorError("Unstable control.")
            x, y, r, b = box
            checkpoint()
            row.update(status="uncertain", before=frame.digest)
            backend.click(window, window.bounds[0]+(x+r)//2, window.bounds[1]+(y+b)//2)
            # An earlier read is only useful when the display must change.
            # Keep the usual delay for unchanged displays (operators, identical
            # results). Preserve the later polling schedule and three-read cap.
            waits = (150, 350, 250) if early_changed_display and step["display"] != expected else (250, 250, 250)
            for wait_ms in waits:
                sleep(wait_ms / 1000)
                report["post_input_wait_requested_ms"] += wait_ms
                checkpoint()
                report["post_input_observations"] += 1
                after = observe()
                if after.window != window:
                    raise OperatorError("Window changed after input.")
                observed, source = screen(after)
                if observed == step["display"]:
                    break
            else:
                raise OperatorError("Expected display not observed.")
            row.update(status="verified" if observed != expected else "dispatched",
                       after=after.digest, source=source)
            progress(f"Key {step['key']}   Display {observed}   {row['status']}")
            expected = observed
            if reuse:
                prior = after
        changed = rows[-1]["status"] == "verified"
        if not changed:
            report["reason"] = "Result matches previous display. Equals cannot be confirmed."
        return {"status": "verified" if changed else "uncertain", "display": expected, "evidence": report}
    except Exception as exc:
        report["reason"] = str(exc) if isinstance(exc, OperatorError) else type(exc).__name__
        report["stopped_at"] = len(rows)
        return {"status": "failed" if len(rows)==1 and rows[0]["status"]=="blocked" else "uncertain",
                "evidence": report}


def execute_task(engine, args):
    plan = plan_task(args.command)
    if not args.apply:
        return {"status": "preview", "plan": plan, "side_effects": False}
    backend = WindowsBackend(args.window, args.tesseract, args.language)
    if args.delay:
        print(f"Clear Calculator and focus it within {args.delay} seconds.", file=sys.stderr, flush=True)
        time.sleep(args.delay)
    with engine.lock():
        engine.history()
        result = perform_task(backend, plan)
        run = uuid.uuid4().hex
        try:
            engine.record(run, "calculator_task", result["status"], result["evidence"])
        except (OSError, OperatorError):
            result.update(status="uncertain", receipt_error="Audit write failed. Do not repeat input.")
        else:
            result["run"] = run
        return result
