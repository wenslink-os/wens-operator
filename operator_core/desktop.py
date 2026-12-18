"""Local OCR and explicitly approved desktop operations on a Windows foreground window."""
from __future__ import annotations

import csv
import ctypes
import hashlib
import io
import re
import shutil
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from .core import OperatorError

def sha(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()

def normalized(value: str) -> str:
    return " ".join(value.casefold().split())

@dataclass(frozen=True)
class Window:
    handle: int
    pid: int
    title: str
    executable: str
    bounds: tuple[int, int, int, int]

def clean_notepad_title(title: str) -> str:
    # Windows Notepad may mark a modified document with a leading or trailing
    # asterisk/dot. Do not otherwise normalize the filename or window title.
    cleaned = re.sub(r"^[*•●] ?", "", title, count=1)
    if cleaned == title:
        cleaned = re.sub(r" ?[*•●](?= - Notepad$|$)", "", title, count=1)
    return cleaned

def same_window(expected: Window, actual: Window, allow_dirty: bool = False) -> bool:
    if (expected.handle, expected.pid, expected.executable, expected.bounds) != (
            actual.handle, actual.pid, actual.executable, actual.bounds):
        return False
    if expected.title == actual.title:
        return True
    return (allow_dirty and expected.executable == "notepad.exe" and
            clean_notepad_title(expected.title) == clean_notepad_title(actual.title))

@dataclass(frozen=True)
class Word:
    text: str
    box: tuple[int, int, int, int]
    line: tuple[str, str, str, str]

@dataclass(frozen=True)
class Frame:
    window: Window
    digest: str
    words: tuple[Word, ...]

def parse_tsv(tsv: str, confidence: float = 60) -> tuple[Word, ...]:
    result = []
    try:
        for row in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
            if None in row or row.get("level") != "5" or not (row.get("text") or "").strip():
                continue
            if float(row["conf"]) < confidence:
                continue
            left, top, width, height = (int(row[key]) for key in ("left", "top", "width", "height"))
            if min(left, top) < 0 or width <= 0 or height <= 0:
                continue
            result.append(Word(row["text"].strip(), (left, top, left+width, top+height),
                               tuple(row[key] for key in ("page_num", "block_num", "par_num", "line_num"))))
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise OperatorError("Invalid OCR output.") from exc
    return tuple(result)

def find_label(words: tuple[Word, ...], label: str) -> list[tuple[int, int, int, int]]:
    needle = normalized(label).split()
    result = []
    if not needle:
        return result
    for i in range(len(words)-len(needle)+1):
        span = words[i:i+len(needle)]
        if all(w.line == span[0].line for w in span) and [normalized(w.text) for w in span] == needle:
            result.append((min(w.box[0] for w in span), min(w.box[1] for w in span),
                           max(w.box[2] for w in span), max(w.box[3] for w in span)))
    return result

def unique_label(frame: Frame, label: str) -> tuple[int, int, int, int]:
    matches = find_label(frame.words, label)
    if len(matches) != 1:
        raise OperatorError(f"Expected exactly one label; found {len(matches)}.")
    return matches[0]

def ocr_png(png: bytes, executable: str, language: str = "eng") -> tuple[Word, ...]:
    if not re.fullmatch(r"[A-Za-z0-9_]+(?:\+[A-Za-z0-9_]+)*", language):
        raise OperatorError("Invalid OCR language code.")
    if len(png) > 32*1024*1024:
        raise OperatorError("Capture exceeds 32 MiB.")
    binary = shutil.which(executable)
    if not binary:
        raise OperatorError("Tesseract not found. Install it locally or provide --tesseract.")
    try:
        result = subprocess.run([binary, "stdin", "stdout", "-l", language, "tsv"],
                                input=png, capture_output=True, timeout=20, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise OperatorError("Tesseract OCR failed or timed out.") from exc
    return parse_tsv(result.stdout.decode("utf-8", errors="replace"))

class WindowsBackend:
    """Load optional screen/input dependencies only for desktop commands."""
    def __init__(self, title: str, tesseract: str = "tesseract", language: str = "eng"):
        if sys.platform != "win32":
            raise OperatorError("The v0.2 desktop adapter supports Windows only.")
        if not title.strip() or len(title) > 512:
            raise OperatorError("An exact foreground window title is required.")
        from ctypes import wintypes as wt
        self.user = ctypes.WinDLL("user32", use_last_error=True)
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.wt = wt
        # Set awareness before importing PyAutoGUI to keep capture and input coordinates aligned.
        try:
            self.user.SetProcessDPIAware()
        except AttributeError:
            pass
        try:
            import pyautogui
            from PIL import ImageGrab
        except ImportError as exc:
            raise OperatorError("Install optional desktop dependencies using install-windows.ps1 -Desktop.") from exc
        self.pointer = pyautogui
        self.grab = ImageGrab.grab
        self.pointer.FAILSAFE = True
        self.pointer.PAUSE = 0.1
        self.title, self.tesseract, self.language = title, tesseract, language
        self.user.GetForegroundWindow.restype = wt.HWND
        self.user.GetWindowTextLengthW.argtypes = [wt.HWND]
        self.user.GetWindowTextLengthW.restype = ctypes.c_int
        self.user.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
        self.user.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
        self.user.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
        self.user.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
        self.kernel.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
        self.kernel.OpenProcess.restype = wt.HANDLE
        self.kernel.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
        self.kernel.CloseHandle.argtypes = [wt.HANDLE]

    def current(self, allow_dirty: bool = False) -> Window:
        wt = self.wt
        hwnd = self.user.GetForegroundWindow()
        if not hwnd:
            raise OperatorError("No foreground window.")
        size = self.user.GetWindowTextLengthW(hwnd)
        title = ctypes.create_unicode_buffer(size+1)
        self.user.GetWindowTextW(hwnd, title, size+1)
        pid = wt.DWORD()
        self.user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        handle = self.kernel.OpenProcess(0x1000, False, pid.value)
        if not handle:
            raise OperatorError("Cannot identify foreground process.")
        try:
            length = wt.DWORD(32768)
            path = ctypes.create_unicode_buffer(length.value)
            if not self.kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(length)):
                raise OperatorError("Cannot identify foreground executable.")
            executable = Path(path.value).name.casefold()
        finally:
            self.kernel.CloseHandle(handle)
        if title.value != self.title:
            if not (allow_dirty and executable == "notepad.exe" and
                    clean_notepad_title(title.value) == clean_notepad_title(self.title)):
                raise OperatorError("Foreground title changed or does not match.")
        rect, point = wt.RECT(), wt.POINT(0, 0)
        if not self.user.GetClientRect(hwnd, ctypes.byref(rect)) or not self.user.ClientToScreen(hwnd, ctypes.byref(point)):
            raise OperatorError("Cannot locate foreground client area.")
        bounds = (point.x, point.y, point.x+rect.right, point.y+rect.bottom)
        width, height = self.pointer.size()
        if bounds[0]<0 or bounds[1]<0 or bounds[2]>width or bounds[3]>height or bounds[2]<=bounds[0] or bounds[3]<=bounds[1]:
            raise OperatorError("Window must fit entirely on the primary screen.")
        return Window(int(hwnd), pid.value, title.value, executable, bounds)

    def observe(self, allow_dirty: bool = False) -> Frame:
        window = self.current(allow_dirty=allow_dirty)
        image = self.grab(bbox=window.bounds)
        expected = (window.bounds[2]-window.bounds[0], window.bounds[3]-window.bounds[1])
        if image.size != expected or image.width*image.height > 12_000_000:
            raise OperatorError("Capture scale mismatch or oversized client area.")
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        png = buffer.getvalue()
        words = ocr_png(png, self.tesseract, self.language)
        if self.current(allow_dirty=allow_dirty) != window:
            raise OperatorError("Foreground changed during OCR.")
        return Frame(window, hashlib.sha256(png).hexdigest(), words)

    def click(self, window: Window, x: int, y: int):
        if self.current() != window:
            raise OperatorError("Foreground changed before pointer movement.")
        self.pointer.moveTo(x, y, duration=0.15)
        if self.current() != window or tuple(self.pointer.position()) != (x, y):
            raise OperatorError("Pointer or foreground changed; click cancelled.")
        self.pointer.click()

    def type_text(self, window: Window, text: str):
        if self.current() != window:
            raise OperatorError("Foreground changed before typing.")
        # One character at a time, checking focus and allowing failsafe interruptions.
        for index, character in enumerate(text):
            if not same_window(window, self.current(allow_dirty=index>0), allow_dirty=index>0):
                raise OperatorError("Foreground identity changed; partial input possible.")
            self.pointer.write(character, interval=0.02)
        if not same_window(window, self.current(allow_dirty=True), allow_dirty=True):
            raise OperatorError("Foreground changed after input; review the result.")

ALLOWED_INPUT_APPS = {"notepad.exe", "calc.exe", "calculatorapp.exe", "calculator.exe"}

class DesktopOperator:
    def __init__(self, backend, sleep=time.sleep):
        self.backend = backend
        self.sleep = sleep

    def inspect(self):
        frame = self.backend.observe()
        return {"status": "observed", "window": frame.window.title, "executable": frame.window.executable,
                "frame_sha256": frame.digest, "words": [{"text": w.text, "box": w.box} for w in frame.words]}

    def perform(self, action: str, target: str, expected: str | None = None, approved: bool = False):
        if action not in ("click", "type"):
            raise OperatorError("Unsupported desktop action.")
        if not isinstance(target, str) or not target.strip() or len(target) > 160:
            raise OperatorError("Target must contain 1–160 characters.")
        if action == "type" and (len(target)>120 or any(not 32<=ord(c)<=126 for c in target)):
            raise OperatorError("Typing is limited to 120 printable ASCII characters.")
        if expected is not None and (not expected.strip() or len(expected)>160):
            raise OperatorError("Invalid expected label.")
        first = self.backend.observe()
        if first.window.executable not in ALLOWED_INPUT_APPS:
            raise OperatorError("Input is limited to Notepad and Calculator in v0.2.")
        if expected and find_label(first.words, expected):
            raise OperatorError("Expected label already exists; cannot prove a new outcome.")
        box = unique_label(first, target) if action == "click" else None
        if not approved:
            return {"status": "preview", "action": action, "target": target,
                    "window": first.window.title, "box": box, "expected": expected, "side_effects": False}
        # Bounded re-observation before dispatch. Never retry a dispatched input.
        recovered = 0
        for _ in range(2):
            second = self.backend.observe()
            if second.window != first.window:
                raise OperatorError("Window identity changed; action cancelled.")
            if expected and find_label(second.words, expected):
                raise OperatorError("Expected label appeared before input; action cancelled.")
            other = unique_label(second, target) if action == "click" else None
            if action == "click" and other == box:
                first = second
                break
            if action == "type" and second.digest == first.digest:
                first = second
                break
            first, box = second, other
            recovered += 1
        else:
            raise OperatorError("Target unstable; action cancelled before dispatch.")
        evidence = {"window_sha256": sha(first.window.title), "target_sha256": sha(target),
                    "before_sha256": first.digest, "reobservations": recovered,
                    "executable": first.window.executable}
        try:
            if action == "click":
                left, top, right, bottom = box
                x = first.window.bounds[0]+(left+right)//2
                y = first.window.bounds[1]+(top+bottom)//2
                if not (first.window.bounds[0]<=x<first.window.bounds[2] and first.window.bounds[1]<=y<first.window.bounds[3]):
                    raise OperatorError("OCR target is outside the client area.")
                self.backend.click(first.window, x, y)
            else:
                self.backend.type_text(first.window, target)
        except Exception as exc:
            # An exception can occur after partial input. Do not claim failure without side effects.
            detail = {"reason": str(exc)} if isinstance(exc, OperatorError) else {}
            return {"status": "uncertain", "evidence": {**evidence, "error": type(exc).__name__, **detail, "retry": False}}
        if not expected:
            return {"status": "dispatched", "evidence": evidence}
        evidence["expected_sha256"] = sha(expected)
        for _ in range(3):
            self.sleep(0.4)
            try:
                after = self.backend.observe(allow_dirty=action == "type")
            except Exception:
                continue
            if not same_window(first.window, after.window, allow_dirty=action == "type"):
                break
            if find_label(after.words, expected):
                return {"status": "verified", "evidence": {**evidence, "after_sha256": after.digest,
                                                            "proof": "new_visible_ocr_label"}}
        return {"status": "uncertain", "evidence": {**evidence, "proof": "expected_label_not_observed", "retry": False}}

def execute_desktop(engine, args):
    if not 0<=args.delay<=15:
        raise OperatorError("Delay must be 0–15 seconds.")
    backend = WindowsBackend(args.window, args.tesseract, args.language)
    operator = DesktopOperator(backend)
    if args.delay:
        print(f"Focus the exact target window within {args.delay} seconds.", file=sys.stderr, flush=True)
        time.sleep(args.delay)
    if args.action == "inspect":
        return operator.inspect()
    with engine.lock():
        engine.history()
        result = operator.perform(args.action, args.target, args.expect, args.apply)
        if args.apply:
            engine.record(uuid.uuid4().hex, "desktop_"+args.action, result["status"], result["evidence"])
        return result
