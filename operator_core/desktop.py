"""Local OCR and explicitly approved desktop operations on a Windows foreground window."""
from __future__ import annotations

import csv
import ctypes
import hashlib
import io
import os
import re
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass, field, replace
from pathlib import Path

from .core import OperatorError
from .ocr_runtime import resolve_tesseract
from .windows_input import WindowsInput
from .native import NativeState, is_calculator, query_calculator, notepad_editor_focus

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
    hosted_pid: int | None = None
    hosted_package: str | None = None

def clean_notepad_title(title: str) -> str:
    # Windows Notepad may mark a modified document with a leading or trailing
    # asterisk/dot. Do not otherwise normalize the filename or window title.
    cleaned = re.sub(r"^[*•●] ?", "", title, count=1)
    if cleaned == title:
        cleaned = re.sub(r" ?[*•●](?= - Notepad$|$)", "", title, count=1)
    return cleaned

def same_window(expected: Window, actual: Window, allow_dirty: bool = False) -> bool:
    if (expected.handle, expected.pid, expected.executable, expected.bounds, expected.hosted_pid, expected.hosted_package) != (
            actual.handle, actual.pid, actual.executable, actual.bounds, actual.hosted_pid, actual.hosted_package):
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
    native: NativeState = NativeState()
    focus: tuple[int, ...] | None = None
    typing_png: bytes | None = field(default=None, repr=False, compare=False)


def caret_like_delta(before: bytes, after: bytes) -> bool:
    """Recognize only a small vertical pixel delta; do not mask any pixels."""
    from PIL import Image, ImageChops
    with Image.open(io.BytesIO(before)) as old, Image.open(io.BytesIO(after)) as new:
        if old.size != new.size or old.mode != new.mode or old.width * old.height > 12_000_000:
            return False
        # ImageGrab returns RGB on Windows. Refuse modes with ambiguous alpha.
        if old.mode != "RGB":
            return False
        box = ImageChops.difference(old, new).getbbox()
    return bool(box and 1 <= box[2]-box[0] <= 3 and 8 <= box[3]-box[1] <= 64)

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

def resolve_target(frame: Frame, label: str):
    if is_calculator(frame.window) and re.fullmatch(r"[0-9]", label.strip()):
        if frame.native.status != "observed":
            raise OperatorError("Calculator digit input requires its native UIA adapter. Install requirements-desktop.txt and retry.")
        candidates = [button.box for button in frame.native.buttons if button.digit == label.strip()]
        if len(candidates) != 1:
            raise OperatorError(f"Expected exactly one native digit button; found {len(candidates)}.")
        return candidates[0], "native_uia"
    return unique_label(frame, label), "ocr"

def require_baseline(frame: Frame, expected: str | None):
    if expected and is_calculator(frame.window) and re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", expected.strip()):
        if frame.native.display is None:
            raise OperatorError("Calculator display baseline unavailable; cannot verify a new result.")

def expected_proof(frame: Frame, expected: str):
    if is_calculator(frame.window) and re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", expected.strip()):
        # A digit on a keypad is not a result. Do not use its OCR label as proof.
        return "new_native_calculator_display" if frame.native.display == expected.strip() else None
    if find_label(frame.words, expected):
        return "new_visible_ocr_label"
    return None

def ocr_png(png: bytes, executable: str, language: str = "eng", *, single_thread: bool = False) -> tuple[Word, ...]:
    if not re.fullmatch(r"[A-Za-z0-9_]+(?:\+[A-Za-z0-9_]+)*", language):
        raise OperatorError("Invalid OCR language code.")
    if len(png) > 32*1024*1024:
        raise OperatorError("Capture exceeds 32 MiB.")
    binary = str(resolve_tesseract(executable).executable)
    # Limit only this OCR subprocess; never change the parent environment.
    # The full screenshot, Tesseract arguments and TSV parser are unchanged.
    env = dict(os.environ, OMP_THREAD_LIMIT="1") if single_thread else None
    try:
        result = subprocess.run([binary, "stdin", "stdout", "-l", language, "tsv"],
                                input=png, capture_output=True, timeout=20, check=True, shell=False,
                                cwd=str(Path(binary).parent), env=env)
    except (OSError, subprocess.SubprocessError) as exc:
        raise OperatorError("Tesseract OCR failed or timed out.") from exc
    return parse_tsv(result.stdout.decode("utf-8", errors="replace"))

class CalculatorOCRReuse:
    """One-use, exact-byte memoization of OCR, local to one Calculator workflow.

    Never cache an observation, window identity, screenshot capture, UIA state,
    a target or an approval. Input dispatch and failed observations clear it.
    """
    MAX_BYTES = 4 * 1024 * 1024
    MAX_RUNTIME_BYTES = 128 * 1024 * 1024

    def __init__(self):
        self._entry = None
        self.calls = 0
        self.hits = 0

    def clear(self):
        self._entry = None

    def stats(self):
        return {"full_ocr_calls": self.calls, "exact_image_ocr_reuses": self.hits}

    @staticmethod
    def _runtime_metadata(binary):
        info = binary.stat()
        return (binary, info.st_dev, info.st_ino, info.st_size,
                info.st_mtime_ns, info.st_ctime_ns, os.environ.get("TESSDATA_PREFIX"))

    @classmethod
    def _runtime_key(cls, binary):
        # Windows may report identical metadata after a same-size rewrite.
        # Hash the entire executable, never use metadata as content identity.
        before = cls._runtime_metadata(binary)
        if before[3] > cls.MAX_RUNTIME_BYTES:
            return None
        digest = hashlib.sha256()
        read = 0
        with binary.open("rb") as stream:
            while True:
                chunk = stream.read(min(1024 * 1024, cls.MAX_RUNTIME_BYTES + 1 - read))
                if not chunk:
                    break
                read += len(chunk)
                if read > cls.MAX_RUNTIME_BYTES:
                    raise OperatorError("OCR runtime grew during fingerprinting.")
                digest.update(chunk)
        if read != before[3] or cls._runtime_metadata(binary) != before:
            raise OperatorError("OCR runtime changed during fingerprinting.")
        return (*before, digest.hexdigest())

    def recognize(self, window, png, executable, language):
        if not is_calculator(window):
            self.clear()
            self.calls += 1
            return ocr_png(png, executable, language)
        if len(png) > self.MAX_BYTES:
            self.clear()
            self.calls += 1
            return ocr_png(png, executable, language, single_thread=True)
        # Resolve every observation, including a cache hit. Missing or changed
        # runtime metadata cannot silently reuse a prior OCR result.
        try:
            binary = resolve_tesseract(executable).executable
            runtime = self._runtime_key(binary)
            if runtime is None:
                self.clear()
                self.calls += 1
                return ocr_png(png, str(binary), language, single_thread=True)
            key = (window, executable, language, runtime, "omp_thread_limit_1")
            prior, self._entry = self._entry, None
            if prior is not None and prior[0] == key and prior[1] == png:
                self.hits += 1
                return prior[2]
            self.calls += 1
            words = ocr_png(png, str(binary), language, single_thread=True)
            if self._runtime_key(binary) != runtime:
                raise OperatorError("OCR runtime changed during recognition.")
            self._entry = (key, png, words)
            return words
        except BaseException:
            self.clear()
            raise


def encode_capture_png(image, *, calculator_fast=False) -> bytes:
    """Lossless full-image PNG; keep the usual encoder outside Calculator."""
    # For RGB captures only, try cheaper lossless compression. If the
    # result exceeds the existing OCR memo bound, use the usual encoding
    # so large images do not lose an otherwise eligible memo hit.
    if calculator_fast and image.mode == "RGB":
        with io.BytesIO() as buffer:
            image.save(buffer, format="PNG", compress_level=1)
            data = buffer.getvalue()
        if len(data) <= CalculatorOCRReuse.MAX_BYTES:
            return data
    with io.BytesIO() as buffer:
        image.save(buffer, format="PNG")
        return buffer.getvalue()


CALCULATOR_PACKAGE = "Microsoft.WindowsCalculator_8wekyb3d8bbwe"
ALLOWED_INPUT_APPS = {"notepad.exe", "calc.exe", "calculatorapp.exe", "calculator.exe"}

def select_hosted_calculator(candidates):
    # Fail closed if the host contains multiple visible non-host processes,
    # or if Windows cannot identify the single child's package family.
    by_pid = {}
    for pid, package in candidates:
        if pid in by_pid and by_pid[pid] != package:
            return None, None
        by_pid[pid] = package
    if len(by_pid) != 1:
        return None, None
    pid, package = next(iter(by_pid.items()))
    if pid <= 0 or not isinstance(package, str) or package.casefold() != CALCULATOR_PACKAGE.casefold():
        return None, None
    return pid, CALCULATOR_PACKAGE

def input_allowed(window: Window) -> bool:
    if window.executable in ALLOWED_INPUT_APPS:
        return True
    return (window.executable == "applicationframehost.exe" and
            window.hosted_pid is not None and window.hosted_pid > 0 and
            window.hosted_pid != window.pid and window.hosted_package == CALCULATOR_PACKAGE)

def configure_dpi():
    if sys.platform == "win32":
        try:
            ctypes.WinDLL("user32").SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


def screen_shift(bounds, size, margin=16):
    l,t,r,b=bounds
    w,h=size
    if 0 <= l < r <= w and 0 <= t < b <= h:
        return 0,0
    if not 0 < r-l <= w-2*margin or not 0 < b-t <= h-2*margin:
        raise OperatorError("Calculator is too large for the primary screen. Resize it.")
    return (w-(r-l))//2-l, (h-(b-t))//2-t


def window_key(window):
    return (window.handle,window.pid,window.title,window.executable,
            window.hosted_pid,window.hosted_package)


def choose_calculator(candidates):
    if len(candidates)!=1:
        raise OperatorError("Open exactly one authenticated Calculator window.")
    return candidates[0]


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
        # Set awareness before screen capture to keep coordinates aligned.
        configure_dpi()
        try:
            from PIL import ImageGrab
        except ImportError as exc:
            raise OperatorError("Install optional desktop dependencies using install-windows.ps1 -Desktop.") from exc
        self.pointer = WindowsInput(self.user)
        self.grab = ImageGrab.grab
        self.title, self.tesseract, self.language = title, tesseract, language
        class GUIThreadInfo(ctypes.Structure):
            _fields_ = [("cbSize", wt.DWORD), ("flags", wt.DWORD),
                        ("hwndActive", wt.HWND), ("hwndFocus", wt.HWND),
                        ("hwndCapture", wt.HWND), ("hwndMenuOwner", wt.HWND),
                        ("hwndMoveSize", wt.HWND), ("hwndCaret", wt.HWND),
                        ("rcCaret", wt.RECT)]
        self.gui_info = GUIThreadInfo
        self.user.GetGUIThreadInfo.argtypes = [wt.DWORD, ctypes.POINTER(GUIThreadInfo)]
        self.user.GetGUIThreadInfo.restype = wt.BOOL
        self.user.IsChild.argtypes = [wt.HWND, wt.HWND]
        self.user.IsChild.restype = wt.BOOL
        self.user.GetForegroundWindow.restype = wt.HWND
        self.user.GetWindowTextLengthW.argtypes = [wt.HWND]
        self.user.GetWindowTextLengthW.restype = ctypes.c_int
        self.user.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
        self.user.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
        self.user.GetWindowThreadProcessId.restype = wt.DWORD
        self.enum_callback = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        self.user.EnumWindows.argtypes = [self.enum_callback, wt.LPARAM]
        self.user.EnumWindows.restype = wt.BOOL
        self.user.IsIconic.argtypes = [wt.HWND]
        self.user.IsIconic.restype = wt.BOOL
        self.user.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
        self.user.GetWindowRect.restype = wt.BOOL
        self.user.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
                                           ctypes.c_int, ctypes.c_int, wt.UINT]
        self.user.SetWindowPos.restype = wt.BOOL
        self.user.SetForegroundWindow.argtypes = [wt.HWND]
        self.user.SetForegroundWindow.restype = wt.BOOL
        self.user.EnumChildWindows.argtypes = [wt.HWND, self.enum_callback, wt.LPARAM]
        self.user.EnumChildWindows.restype = wt.BOOL
        self.user.IsWindowVisible.argtypes = [wt.HWND]
        self.user.IsWindowVisible.restype = wt.BOOL
        self.user.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
        self.user.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
        self.kernel.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
        self.kernel.OpenProcess.restype = wt.HANDLE
        self.kernel.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
        self.kernel.CloseHandle.argtypes = [wt.HANDLE]
        self.kernel.GetSystemDirectoryW.argtypes = [wt.LPWSTR, wt.UINT]
        self.kernel.GetSystemDirectoryW.restype = wt.UINT
        self.kernel.GetPackageFamilyName.argtypes = [wt.HANDLE, ctypes.POINTER(wt.UINT), wt.LPWSTR]
        self.kernel.GetPackageFamilyName.restype = wt.LONG

    def _package_family(self, pid: int):
        wt = self.wt
        handle = self.kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return None
        try:
            size = wt.UINT(0)
            result = self.kernel.GetPackageFamilyName(handle, ctypes.byref(size), None)
            if result != 122 or not 1 < size.value <= 512:
                return None
            buffer = ctypes.create_unicode_buffer(size.value)
            if self.kernel.GetPackageFamilyName(handle, ctypes.byref(size), buffer) != 0:
                return None
            return buffer.value
        finally:
            self.kernel.CloseHandle(handle)

    def _hosted_calculator(self, hwnd: int, host_pid: int, host_path: str):
        # Only use the actual System32 ApplicationFrameHost, never another
        # executable with the same basename.
        system_dir = ctypes.create_unicode_buffer(32768)
        size = self.kernel.GetSystemDirectoryW(system_dir, len(system_dir))
        if not 0 < size < len(system_dir):
            return None, None
        trusted = os.path.join(system_dir.value, "ApplicationFrameHost.exe")
        if os.path.normcase(os.path.normpath(host_path)) != os.path.normcase(os.path.normpath(trusted)):
            return None, None
        children = set()
        failed = False

        @self.enum_callback
        def visit(child, _):
            nonlocal failed
            try:
                if self.user.IsWindowVisible(child):
                    pid = self.wt.DWORD()
                    if not self.user.GetWindowThreadProcessId(child, ctypes.byref(pid)) or not pid.value:
                        failed = True
                        return False
                    if pid.value != host_pid:
                        children.add(pid.value)
                return True
            except Exception:
                failed = True
                return False

        self.user.EnumChildWindows(hwnd, visit, 0)
        if failed or len(children) != 1:
            return None, None
        return select_hosted_calculator((pid, self._package_family(pid)) for pid in children)

    def current(self, allow_dirty: bool = False) -> Window:
        return self.identify(self.user.GetForegroundWindow(), allow_dirty=allow_dirty)

    def identify(self, hwnd, allow_dirty=False, fit=True, authenticate=False):
        wt = self.wt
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
            host_path = path.value
            executable = Path(host_path).name.casefold()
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
        if fit and (bounds[0]<0 or bounds[1]<0 or bounds[2]>width or bounds[3]>height or bounds[2]<=bounds[0] or bounds[3]<=bounds[1]):
            raise OperatorError("Window must fit entirely on the primary screen.")
        hosted_pid, hosted_package = (None, None)
        if executable == "applicationframehost.exe":
            hosted_pid, hosted_package = self._hosted_calculator(hwnd, pid.value, host_path)
        window = Window(int(hwnd), pid.value, title.value, executable, bounds, hosted_pid, hosted_package)
        if authenticate:
            if not is_calculator(window):
                raise OperatorError("Calculator identity not verified.")
            if executable != "applicationframehost.exe":
                family = self._package_family(pid.value)
                system_dir = ctypes.create_unicode_buffer(32768)
                n = self.kernel.GetSystemDirectoryW(system_dir, len(system_dir))
                legacy = (0<n<len(system_dir) and
                          os.path.normcase(os.path.normpath(host_path)) ==
                          os.path.normcase(os.path.join(system_dir.value,"calc.exe")))
                if not legacy and (family or "").casefold()!=CALCULATOR_PACKAGE.casefold():
                    raise OperatorError("Untrusted Calculator executable.")
        return window

    def find_calculator(self):
        candidates=[]
        @self.enum_callback
        def visit(hwnd, _):
            if self.user.IsWindowVisible(hwnd) and not self.user.IsIconic(hwnd):
                try:
                    candidates.append(self.identify(hwnd,fit=False,authenticate=True))
                except OperatorError:
                    pass
            return True
        if not self.user.EnumWindows(visit,0):
            raise OperatorError("Window enumeration failed.")
        return choose_calculator(candidates)

    def prepare_calculator(self, checkpoint, *, activate=True, expected=None):
        target=self.find_calculator()
        if expected is not None and window_key(target)!=window_key(expected):
            raise OperatorError("Calculator identity changed.")
        checkpoint()
        fresh=self.identify(target.handle,fit=False,authenticate=True)
        if window_key(fresh)!=window_key(target):
            raise OperatorError("Calculator identity changed.")
        dx,dy=screen_shift(fresh.bounds,self.pointer.size())
        if dx or dy:
            rect=self.wt.RECT()
            if not self.user.GetWindowRect(target.handle,ctypes.byref(rect)):
                raise OperatorError("Cannot locate Calculator outer bounds.")
            checkpoint()
            if not self.user.SetWindowPos(target.handle,None,rect.left+dx,rect.top+dy,0,0,0x0015):
                raise OperatorError("Cannot move Calculator inside the primary screen.")
        checkpoint()
        ready=self.identify(target.handle,authenticate=True)
        if window_key(ready)!=window_key(target):
            raise OperatorError("Calculator identity changed.")
        if activate and int(self.user.GetForegroundWindow() or 0)!=ready.handle:
            checkpoint()
            self.user.SetForegroundWindow(ready.handle)
        # Windows may refuse activation. Never bypass the operating system's focus rules.
        return ready


    def _foreground_focus_state(self, window: Window):
        """Read the actual foreground input queue, not the root HWND's thread."""
        if int(self.user.GetForegroundWindow() or 0) != window.handle:
            raise OperatorError("Keyboard foreground window changed.")
        pid = self.wt.DWORD()
        thread = self.user.GetWindowThreadProcessId(window.handle, ctypes.byref(pid))
        info = self.gui_info()
        info.cbSize = ctypes.sizeof(info)
        if not thread or pid.value != window.pid or not self.user.GetGUIThreadInfo(0, ctypes.byref(info)):
            raise OperatorError("Foreground keyboard thread could not be verified.")
        if info.flags & 0x1e or info.hwndMenuOwner or info.hwndMoveSize:
            raise OperatorError("Keyboard input blocked: menu or move/resize is active.")
        if info.hwndCapture:
            raise OperatorError("Keyboard input blocked: mouse capture is active. Release the mouse button.")
        active, focus = int(info.hwndActive or 0), int(info.hwndFocus or 0)
        if active and active != window.handle:
            raise OperatorError("Keyboard active window is not the target.")
        identity = None
        if focus:
            if focus != window.handle and not self.user.IsChild(window.handle, focus):
                raise OperatorError("Keyboard focus is outside the target window.")
            focus_pid = self.wt.DWORD()
            focus_thread = self.user.GetWindowThreadProcessId(focus, ctypes.byref(focus_pid))
            allowed = {window.pid}
            if window.hosted_pid:
                allowed.add(window.hosted_pid)
            if not focus_thread or focus_pid.value not in allowed:
                raise OperatorError("Keyboard focus process changed.")
            identity = (focus, int(focus_thread), int(focus_pid.value))
        if int(self.user.GetForegroundWindow() or 0) != window.handle:
            raise OperatorError("Keyboard foreground window changed.")
        return active, identity

    def keyboard_focus(self, window: Window) -> tuple[int, ...]:
        """Bind to native focused HWND, or a positively identified Notepad editor."""
        active, identity = self._foreground_focus_state(window)
        if active == window.handle and identity and (
                window.executable != "notepad.exe" or identity[0] != window.handle):
            return identity
        if window.executable != "notepad.exe":
            raise OperatorError("Keyboard focus is unavailable.")
        # No fallback for a conflicting HWND, foreign process, active menu,
        # capture, or API failure: those are rejected by the native check above.
        editor = notepad_editor_focus(window)
        if editor is None:
            raise OperatorError("Notepad text editor focus could not be verified. Click inside the document body.")
        if self._foreground_focus_state(window) != (active, identity):
            raise OperatorError("Keyboard focus changed during editor verification.")
        # Zero cannot be a legitimate HWND, so native and UIA identities
        # cannot compare equal. A changed runtime ID always cancels typing.
        return (0, window.pid, active, *(identity or (0, 0, 0)), *editor)

    def capture_png(self, window: Window) -> bytes:
        image = self.grab(bbox=window.bounds)
        expected = (window.bounds[2]-window.bounds[0], window.bounds[3]-window.bounds[1])
        if image.size != expected or image.width*image.height > 12_000_000:
            raise OperatorError("Capture scale mismatch or oversized client area.")
        return encode_capture_png(image, calculator_fast=(
            getattr(self, "_calculator_fast_capture", False) and is_calculator(window)
        ))

    def observe(self, allow_dirty: bool = False, typing: bool = False) -> Frame:
        cache = getattr(self, "_calculator_ocr_reuse", None)
        timing = getattr(self, "_calculator_observation_timing", None)
        try:
            started = time.perf_counter_ns()
            window = self.current(allow_dirty=allow_dirty)
            focus = self.keyboard_focus(window) if typing else None
            identified = time.perf_counter_ns()
            png = self.capture_png(window)
            captured = time.perf_counter_ns()
            if cache is not None and not typing and not allow_dirty and is_calculator(window):
                words = cache.recognize(window, png, self.tesseract, self.language)
            else:
                if cache is not None:
                    cache.clear()
                words = ocr_png(png, self.tesseract, self.language)
            recognized = time.perf_counter_ns()
            if getattr(self, "_calculator_process_prefilter", False) and is_calculator(window):
                native = query_calculator(window, process_prefilter=True)
            else:
                native = query_calculator(window)
            queried = time.perf_counter_ns()
            if self.current(allow_dirty=allow_dirty) != window:
                raise OperatorError("Foreground changed during OCR.")
            if typing and self.keyboard_focus(window) != focus:
                raise OperatorError("Keyboard focus changed during OCR.")
            frame = Frame(window, hashlib.sha256(png).hexdigest(), words, native, focus, png if typing else None)
            if timing is not None:
                finished = time.perf_counter_ns()
                timing["completed_observations"] += 1
                for name, elapsed in (
                    ("identity_ns", identified - started + finished - queried),
                    ("capture_ns", captured - identified),
                    ("ocr_ns", recognized - captured),
                    ("uia_ns", queried - recognized),
                ):
                    timing[name] += elapsed
            return frame
        except BaseException:
            if cache is not None:
                cache.clear()
            raise

    def _typing_checkpoint(self, frame: Frame):
        if hasattr(self, "stop_check"):
            self.stop_check()
        if self.current() != frame.window or self.keyboard_focus(frame.window) != frame.focus:
            raise OperatorError("Window or keyboard focus changed before typing.")

    def confirm_typing(self, frame: Frame, sleep=time.sleep) -> tuple[Frame, int, bool]:
        """Require two fresh exact snapshots of an OCR-checked state.

        For Notepad, one persistent caret-like vertical delta can be reviewed
        by OCR and then confirmed again. All other changes remain unapproved.
        """
        if frame.focus is None:
            raise OperatorError("Keyboard focus was not recorded.")
        approved = {frame.digest: frame}
        refreshed = False
        samples = 0
        for phase in range(2):
            deadline = time.monotonic() + 3.0
            previous = None
            for _ in range(20):
                if time.monotonic() >= deadline:
                    break
                self._typing_checkpoint(frame)
                png = self.capture_png(frame.window)
                self._typing_checkpoint(frame)
                samples += 1
                digest = hashlib.sha256(png).hexdigest()
                if digest == previous and time.monotonic() < deadline:
                    if digest in approved:
                        return approved[digest], samples, refreshed
                    if (not refreshed and frame.window.executable == "notepad.exe"
                            and frame.typing_png is not None
                            and caret_like_delta(frame.typing_png, png)):
                        # Re-read the exact alternate frame; reject text/box
                        # changes and recheck identity after potentially slow OCR.
                        words = ocr_png(png, self.tesseract, self.language)
                        self._typing_checkpoint(frame)
                        if words != frame.words:
                            raise OperatorError("Visible OCR content changed; typing cancelled.")
                        approved[digest] = replace(frame, digest=digest, words=words, typing_png=png)
                        refreshed = True
                        break
                previous = digest
                sleep(0.075)
            else:
                break
            # Only a single re-review may start a second sampling phase.
            if not refreshed or phase:
                break
        raise OperatorError("Target unstable; action cancelled before dispatch.")

    def click(self, window: Window, x: int, y: int):
        cache = getattr(self, "_calculator_ocr_reuse", None)
        if cache is not None:
            cache.clear()
        if self.current() != window:
            raise OperatorError("Foreground changed before pointer movement.")
        self.pointer.moveTo(x, y, duration=0.15)
        if self.current() != window or tuple(self.pointer.position()) != (x, y):
            raise OperatorError("Pointer or foreground changed; click cancelled.")
        if hasattr(self, "stop_check"):
            self.stop_check()
        self.pointer.click()

    def type_text(self, window: Window, text: str, expected_focus=None):
        if self.current() != window:
            raise OperatorError("Foreground changed before typing.")
        focus = self.keyboard_focus(window)
        if expected_focus is not None and expected_focus != focus:
            raise OperatorError("Keyboard focus changed before typing.")
        # One character at a time, checking focus and allowing failsafe interruptions.
        for index, character in enumerate(text):
            if not same_window(window, self.current(allow_dirty=index>0), allow_dirty=index>0):
                raise OperatorError("Foreground identity changed; partial input possible.")
            if hasattr(self, "stop_check"):
                self.stop_check()
            if self.keyboard_focus(window) != focus:
                raise OperatorError("Keyboard focus changed; partial input possible.")
            self.pointer.write(character, interval=0.02)
        if (not same_window(window, self.current(allow_dirty=True), allow_dirty=True)
                or self.keyboard_focus(window) != focus):
            raise OperatorError("Foreground or keyboard focus changed after input; review the result.")

class DesktopOperator:
    def __init__(self, backend, sleep=time.sleep):
        self.backend = backend
        self.sleep = sleep

    def inspect(self):
        frame = self.backend.observe()
        return {"status": "observed", "window": frame.window.title, "executable": frame.window.executable,
                "hosted_pid": frame.window.hosted_pid, "hosted_package": frame.window.hosted_package,
                "native_status": frame.native.status, "native_display": frame.native.display,
                "native_buttons": [{"digit": b.digit, "automation_id": b.automation_id, "box": b.box} for b in frame.native.buttons],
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
        first = self.backend.observe(typing=True) if action == "type" else self.backend.observe()
        if not input_allowed(first.window):
            raise OperatorError("Input requires an allowlisted executable or an authenticated Calculator package inside the trusted Windows host.")
        require_baseline(first, expected)
        if expected and expected_proof(first, expected):
            raise OperatorError("Expected label already exists; cannot prove a new outcome.")
        box, locator = resolve_target(first, target) if action == "click" else (None, "keyboard")
        if not approved:
            return {"status": "preview", "action": action, "target": target,
                    "window": first.window.title, "box": box, "locator": locator, "expected": expected, "side_effects": False}
        # Bounded re-observation before dispatch. Never retry a dispatched input.
        recovered = 0
        stability_samples = None
        stability_refreshed = False
        baseline_digest = first.digest
        if action == "type" and isinstance(self.backend, WindowsBackend):
            first, stability_samples, stability_refreshed = self.backend.confirm_typing(first, sleep=self.sleep)
            require_baseline(first, expected)
            if expected and expected_proof(first, expected):
                raise OperatorError("Expected label appeared before input; action cancelled.")
        else:
            for _ in range(2):
                second = self.backend.observe()
                if second.window != first.window:
                    raise OperatorError("Window identity changed; action cancelled.")
                require_baseline(second, expected)
                if expected and expected_proof(second, expected):
                    raise OperatorError("Expected label appeared before input; action cancelled.")
                other, other_locator = resolve_target(second, target) if action == "click" else (None, "keyboard")
                if action == "click" and other == box and other_locator == locator:
                    first = second
                    break
                if action == "type" and second.digest == first.digest:
                    first = second
                    break
                first, box, locator = second, other, other_locator
                recovered += 1
            else:
                raise OperatorError("Target unstable; action cancelled before dispatch.")
        evidence = {"window_sha256": sha(first.window.title), "target_sha256": sha(target),
                    "before_sha256": first.digest, "reobservations": recovered, "locator": locator,
                    "executable": first.window.executable, "hosted_package": first.window.hosted_package}
        if stability_samples is not None:
            evidence.update(stability_samples=stability_samples, keyboard_focus_guard="matched",
                            stability_refreshed=stability_refreshed, baseline_sha256=baseline_digest,
                            keyboard_focus_method="uia-editor" if first.focus and first.focus[0] == 0 else "win32")
        try:
            if action == "click":
                left, top, right, bottom = box
                x = first.window.bounds[0]+(left+right)//2
                y = first.window.bounds[1]+(top+bottom)//2
                if not (first.window.bounds[0]<=x<first.window.bounds[2] and first.window.bounds[1]<=y<first.window.bounds[3]):
                    raise OperatorError("OCR target is outside the client area.")
                self.backend.click(first.window, x, y)
            else:
                if first.focus is not None:
                    self.backend.type_text(first.window, target, expected_focus=first.focus)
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
            except Exception as exc:
                return {"status": "uncertain", "evidence": {**evidence, "proof": "observation_failed",
                        "error": type(exc).__name__, "retry": False}}
            if not same_window(first.window, after.window, allow_dirty=action == "type"):
                break
            proof = expected_proof(after, expected)
            if proof:
                return {"status": "verified", "evidence": {**evidence, "after_sha256": after.digest,
                                                            "proof": proof}}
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
