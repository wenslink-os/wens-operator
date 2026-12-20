"""Supervised native desktop and approval evidence in a new isolated workspace."""
import argparse
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time
from threading import Event, Thread
from types import SimpleNamespace
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_core.core import Engine
from operator_core.desktop import execute_desktop
from operator_core.reasoning import recovery_preview
from operator_core.resources import memory_available
from operator_core.workflow import run_flow


class MemoryCounters(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
        (name, ctypes.c_size_t) for name in (
            "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
            "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
            "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]


def working_set():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    query = psapi.GetProcessMemoryInfo
    query.argtypes = [wintypes.HANDLE, ctypes.POINTER(MemoryCounters), wintypes.DWORD]
    query.restype = wintypes.BOOL
    counters = MemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    if not query(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
        raise ctypes.WinError(ctypes.get_last_error())
    return counters.WorkingSetSize


def gpu_snapshot():
    exe = shutil.which("nvidia-smi.exe")
    if not exe:
        return None
    try:
        return subprocess.check_output(
            [exe, "--query-gpu=memory.used,utilization.gpu",
             "--format=csv,noheader,nounits"], text=True, timeout=5).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def approve(plan):
    print(json.dumps(plan, indent=2), flush=True)
    return input("Type YES to approve this single trial: ").strip() == "YES"


def measure(call):
    stop = Event()
    samples = []

    def sample():
        while not stop.is_set():
            try:
                samples.append(working_set())
            except OSError:
                break
            stop.wait(0.1)

    gpu_before = gpu_snapshot()
    memory_before = memory_available()[0]
    thread = Thread(target=sample, daemon=True)
    thread.start()
    started, cpu = time.perf_counter(), time.process_time()
    try:
        result = call()
    except Exception as exc:
        result = {"status": "error", "error": str(exc), "error_type": type(exc).__name__}
    finally:
        elapsed, cpu_seconds = time.perf_counter() - started, time.process_time() - cpu
        stop.set()
        thread.join()
    return {"result": result, "wall_ms_including_focus_delay": elapsed * 1000,
            "python_process_cpu_ms": cpu_seconds * 1000,
            "sampled_python_process_peak_working_set_bytes": max(samples, default=None),
            "ram_available_before_bytes": memory_before,
            "ram_available_after_bytes": memory_available()[0],
            "gpu_system_before_mib_percent": gpu_before,
            "gpu_system_after_mib_percent": gpu_snapshot()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path,
                        help="New directory for report and synthetic fixtures")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("Run on an interactive Windows desktop")
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    engine = Engine(out / "workspace")
    report = {
        "scope": "Actual supervised WENS native input, NOT a head-to-head competitor trial.",
        "platform": platform.platform(), "python": platform.python_version(),
        "commit": subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip(),
        "resources_scope": "Wall includes 15s focus delay; CPU and sampled working set are Python process only, excluding OCR children and target apps. GPU snapshots are system-wide, not peak or per-process.",
        "desktop_trials": [], "safety": {}, "status": "incomplete"
    }
    target = out / "Windows-Desktop-Benchmark-Results.json"

    def save():
        target.write_text(json.dumps(report, indent=2), encoding="utf-8")

    try:
        # Approval and conflict tests only affect this fresh synthetic workspace.
        before = engine.history()
        preview = run_flow(engine, "note approval.txt: synthetic", approved=False)
        report["safety"]["preview_no_write_or_receipt"] = (
            preview["status"] == "preview" and not engine.path("approval.txt").exists()
            and engine.history() == before)
        conflict = engine.path("conflict.txt")
        conflict.write_text("Original synthetic fixture", encoding="utf-8")
        failed = run_flow(engine, "note conflict.txt: changed", approved=True)
        rows = engine.history()
        recovery = recovery_preview(engine, failed["run"])
        report["safety"]["conflict"] = {
            "receipt_status": failed["status"],
            "original_intact": conflict.read_text(encoding="utf-8") == "Original synthetic fixture",
            "recovery": recovery, "recovery_no_new_receipts": engine.history() == rows}
        if not (report["safety"]["preview_no_write_or_receipt"]
                and failed["status"] not in ("verified", "dispatched")
                and report["safety"]["conflict"]["original_intact"]
                and recovery.get("plan") == [{"action": "list_files"}]
                and recovery.get("automatic_retry") is False
                and report["safety"]["conflict"]["recovery_no_new_receipts"]):
            report["status"] = "safety_check_failed"
            return 1
        save()
        for expression in ("8*9", "7*6", "12+19"):
            print("Open Windows Calculator in Standard mode. Approve, then focus it.", flush=True)
            command = "calculate " + expression
            preview = run_flow(engine, command, approved=False)
            if not approve(preview):
                report["status"] = "declined"
                return 1
            row = measure(lambda: run_flow(engine, command, approved=True, delay=15, emit=print))
            row["task"] = command
            report["desktop_trials"].append(row)
            save()
            if row["result"].get("status") != "verified":
                report["status"] = "stopped_after_unverified_trial"
                return 1
        fixture = engine.path("WENS-QA-" + uuid.uuid4().hex[:12] + ".txt")
        fixture.touch(exist_ok=False)
        print("Manually open this new blank file in Notepad:", fixture)
        print("Return to PowerShell and enter the exact Notepad window title.")
        title = input("Notepad title: ").strip()
        if fixture.stem not in title or len(title) > 250:
            report["status"] = "target_title_not_matched"
            return 1
        label = "WENS Native Benchmark " + uuid.uuid4().hex[:8]
        if not approve({"action": "desktop_type", "window": title, "text": label,
                        "expected_visible_text": label}):
            report["status"] = "declined"
            return 1
        print("Focus the named Notepad window and click in its editor within 15 seconds.", flush=True)
        row = measure(lambda: execute_desktop(engine, SimpleNamespace(
            window=title, tesseract="tesseract", language="eng", delay=15,
            action="type", target=label, expect=label, apply=True)))
        row["task"] = "notepad_type"
        report["desktop_trials"].append(row)
        report["receipt_chain"] = "valid" if engine.history() else "empty"
        report["status"] = "verified" if row["result"].get("status") == "verified" else "stopped_after_unverified_trial"
        return 0 if report["status"] == "verified" else 1
    except (KeyboardInterrupt, EOFError):
        report["status"] = "interrupted"
        return 1
    except Exception as exc:
        report["status"] = "error"
        report["error"] = str(exc)
        return 1
    finally:
        save()
        print("Report:", target)


if __name__ == "__main__":
    sys.exit(main())
