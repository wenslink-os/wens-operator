"""Non-executing dependency inventory."""
import importlib.util
import shutil
import sys
from .resources import snapshot
from .ocr_runtime import discover_tesseract, discover_path


def inspect_dependencies(engine):
    modules = {}
    for name in ("tkinter","PIL","pywinauto","playwright","vosk","sounddevice"):
        try:
            modules[name] = importlib.util.find_spec(name) is not None
        except (ImportError, ValueError):
            modules[name] = False
    ocr = discover_tesseract()
    return {"status":"observed", "resources":snapshot(engine.root),
            "module_discovery":modules, "tesseract_on_path":discover_path() is not None,
            "tesseract_available":ocr is not None,
            "tesseract_discovery":ocr.source if ocr else None,
            "llama_server_on_path":bool(shutil.which("llama-server")),
            "windows_semantic_supported":sys.platform=="win32",
            "scope":"Discovery only, not proof that dependencies, model or desktop actions work."}
