"""Discover a locally installed Tesseract without modifying PATH or running it."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import sys
from dataclasses import dataclass

from .core import OperatorError


@dataclass(frozen=True)
class OCRRuntime:
    executable: Path
    source: str


def _file(path: Path, windows: bool, automatic: bool = False) -> Path | None:
    try:
        if not path.is_absolute():
            return None
        resolved = path.resolve(strict=True)
        if not resolved.is_file():
            return None
        if windows:
            if resolved.suffix.casefold() != ".exe":
                return None
            if automatic and (resolved.name.casefold() != "tesseract.exe" or
                              resolved.parent != path.parent.resolve(strict=True)):
                return None
        elif not os.access(resolved, os.X_OK):
            return None
        return resolved
    except (OSError, RuntimeError, ValueError):
        return None


def _directory(value: str) -> Path | None:
    if not value:
        return None
    path = Path(value.strip('"'))
    return path if path.is_absolute() else None


def discover_path(*, windows: bool | None = None, environ=None) -> OCRRuntime | None:
    windows = sys.platform == "win32" if windows is None else windows
    environ = os.environ if environ is None else environ
    if not windows:
        found = shutil.which("tesseract", path=environ.get("PATH", os.defpath))
        binary = _file(Path(found).absolute(), False) if found else None
        return OCRRuntime(binary, "path") if binary else None
    cwd = Path.cwd().resolve()
    # shutil.which on Windows may search the current directory or PATHEXT.
    # Search only explicit absolute PATH directories and the exact .exe name.
    for entry in environ.get("PATH", "").split(os.pathsep):
        folder = _directory(entry)
        if folder is None:
            continue
        try:
            if folder.resolve(strict=True) == cwd:
                continue
        except (OSError, RuntimeError, ValueError):
            continue
        binary = _file(folder / "tesseract.exe", True, automatic=True)
        if binary:
            return OCRRuntime(binary, "path")
    return None


def discover_tesseract(*, windows: bool | None = None, environ=None) -> OCRRuntime | None:
    windows = sys.platform == "win32" if windows is None else windows
    environ = os.environ if environ is None else environ
    if windows:
        # A standard installation takes precedence over PATH. No registry
        # commands, recursive searches, network access or runtime changes.
        for key in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
            folder = _directory(environ.get(key, ""))
            if folder is None:
                continue
            binary = _file(folder / "Tesseract-OCR" / "tesseract.exe", True, automatic=True)
            if binary:
                return OCRRuntime(binary, "standard_install")
    return discover_path(windows=windows, environ=environ)


def resolve_tesseract(executable: str = "tesseract", *, windows: bool | None = None,
                      environ=None) -> OCRRuntime:
    windows = sys.platform == "win32" if windows is None else windows
    default = executable.casefold() in {"tesseract", "tesseract.exe"} if windows else executable == "tesseract"
    if default:
        found = discover_tesseract(windows=windows, environ=environ)
        if found:
            return found
        raise OperatorError("Tesseract not found. Install it locally or provide --tesseract with its absolute path.")
    # An explicit override never silently falls back to automatic discovery.
    # On Windows require a selected absolute .exe rather than a shell script.
    if windows:
        path = Path(executable)
        if not path.is_absolute() or path.suffix.casefold() != ".exe":
            raise OperatorError("Select a trusted Tesseract .exe by absolute path, not a shell script.")
        binary = _file(path, True)
    else:
        found = shutil.which(executable)
        binary = _file(Path(found).absolute(), False) if found else None
    if not binary:
        raise OperatorError("Selected Tesseract executable not found or invalid.")
    return OCRRuntime(binary, "explicit")
