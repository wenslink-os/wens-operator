"""Non-executing dependency inventory."""
import importlib.util
import shutil
import sys
from .resources import snapshot


def inspect_dependencies(engine):
    modules = {}
    for name in ("tkinter","PIL","pyautogui","pywinauto","playwright","vosk","sounddevice"):
        try:
            modules[name] = importlib.util.find_spec(name) is not None
        except (ImportError, ValueError):
            modules[name] = False
    return {"status":"observed", "resources":snapshot(engine.root),
            "module_discovery":modules, "tesseract_on_path":bool(shutil.which("tesseract")),
            "llama_server_on_path":bool(shutil.which("llama-server")),
            "windows_semantic_supported":sys.platform=="win32",
            "scope":"Discovery only, not proof that dependencies, model or desktop actions work."}
