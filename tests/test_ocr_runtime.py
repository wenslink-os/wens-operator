from pathlib import Path
import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch, Mock

from operator_core.core import OperatorError, Engine
from operator_core.ocr_runtime import discover_tesseract, discover_path, resolve_tesseract
from operator_core.desktop import ocr_png
from operator_core.doctor import inspect_dependencies


class OCRRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.standard = self.root / "Program Files" / "Tesseract-OCR" / "tesseract.exe"
        self.other = self.root / "tools" / "tesseract.exe"
        self.env = {"ProgramFiles": str(self.standard.parent.parent), "PATH": ""}

    def put(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"fixture; not executed")
        return path.resolve()

    def test_standard_install_without_path(self):
        expected = self.put(self.standard)
        result = resolve_tesseract(windows=True, environ=self.env)
        self.assertEqual(result.executable, expected)
        self.assertEqual(result.source, "standard_install")
        self.assertIsNone(discover_path(windows=True, environ=self.env))

    def test_prefer_standard_to_path(self):
        expected = self.put(self.standard)
        self.put(self.other)
        env = dict(self.env, PATH=str(self.other.parent))
        self.assertEqual(resolve_tesseract(windows=True, environ=env).executable, expected)

    def test_programw6432_preference(self):
        self.put(self.standard)
        other = self.root / "Native Program Files" / "Tesseract-OCR" / "tesseract.exe"
        expected = self.put(other)
        env = dict(self.env, ProgramW6432=str(other.parent.parent))
        self.assertEqual(resolve_tesseract(windows=True, environ=env).executable, expected)

    def test_path_fallback(self):
        expected = self.put(self.other)
        env = dict(self.env, PATH=str(self.other.parent))
        result = resolve_tesseract(windows=True, environ=env)
        self.assertEqual(result.executable, expected)
        self.assertEqual(result.source, "path")

    def test_relative_and_cwd_path_ignored(self):
        self.put(self.other)
        env = {"PATH": os.pathsep.join(("", ".", "tools", str(self.other.parent)))}
        with patch("operator_core.ocr_runtime.Path.cwd", return_value=self.other.parent):
            self.assertIsNone(discover_tesseract(windows=True, environ=env))

    def test_no_shell_script_fallback(self):
        self.put(self.other.with_suffix(".cmd"))
        self.put(self.standard.with_suffix(".bat"))
        env = dict(self.env, PATH=str(self.other.parent))
        with self.assertRaises(OperatorError):
            resolve_tesseract(windows=True, environ=env)

    def test_explicit_override_and_missing_no_fallback(self):
        self.put(self.standard)
        expected = self.put(self.other)
        result = resolve_tesseract(str(self.other), windows=True, environ=self.env)
        self.assertEqual(result.executable, expected)
        self.assertEqual(result.source, "explicit")
        self.other.unlink()
        with self.assertRaises(OperatorError):
            resolve_tesseract(str(self.other), windows=True, environ=self.env)

    def test_explicit_relative_and_shell_rejected(self):
        for value in ("tools/tesseract.exe", "tesseract.cmd", str(self.other.with_suffix(".bat"))):
            with self.subTest(value=value), self.assertRaises(OperatorError):
                resolve_tesseract(value, windows=True, environ=self.env)

    def test_relative_programfiles_ignored(self):
        self.assertIsNone(discover_tesseract(windows=True, environ={"ProgramFiles": "relative", "PATH": ""}))

    def test_ocr_dispatch_uses_resolved_binary_without_path_change(self):
        expected = self.put(self.standard)
        with patch("operator_core.desktop.resolve_tesseract",
                   return_value=resolve_tesseract(windows=True, environ=self.env)), \
             patch("operator_core.desktop.subprocess.run", return_value=Mock(stdout=b"")) as launch:
            self.assertEqual(ocr_png(b"fixture", "tesseract"), ())
            self.assertEqual(launch.call_args.args[0][0], str(expected))
            self.assertFalse(launch.call_args.kwargs["shell"])
            self.assertEqual(launch.call_args.kwargs["cwd"], str(expected.parent))
            self.assertEqual(launch.call_args.kwargs["timeout"], 20)
            self.assertEqual(launch.call_args.kwargs["input"], b"fixture")

    def test_calculator_thread_limit_only_changes_child_environment(self):
        expected = self.put(self.standard)
        runtime = resolve_tesseract(windows=True, environ=self.env)
        with patch.dict(os.environ, {"OMP_THREAD_LIMIT": "4", "TESSDATA_PREFIX": "fixture"}), \
             patch("operator_core.desktop.resolve_tesseract", return_value=runtime), \
             patch("operator_core.desktop.subprocess.run", return_value=Mock(stdout=b"")) as launch:
            self.assertEqual(ocr_png(b"fixture", "tesseract", single_thread=True), ())
            optimized = launch.call_args
            self.assertEqual(ocr_png(b"fixture", "tesseract"), ())
            baseline = launch.call_args
            self.assertEqual(optimized.args, baseline.args)
            self.assertEqual(optimized.args[0][0], str(expected))
            self.assertEqual({k: v for k, v in optimized.kwargs.items() if k != "env"},
                             {k: v for k, v in baseline.kwargs.items() if k != "env"})
            self.assertEqual(optimized.kwargs["env"], dict(os.environ, OMP_THREAD_LIMIT="1"))
            self.assertIsNone(baseline.kwargs["env"])
            self.assertEqual(os.environ["OMP_THREAD_LIMIT"], "4")

    def test_calculator_thread_limit_does_not_retry_failed_ocr(self):
        self.put(self.standard)
        runtime = resolve_tesseract(windows=True, environ=self.env)
        with patch("operator_core.desktop.resolve_tesseract", return_value=runtime), \
             patch("operator_core.desktop.subprocess.run", side_effect=subprocess.TimeoutExpired("tesseract", 20)) as launch:
            with self.assertRaisesRegex(OperatorError, "failed or timed out"):
                ocr_png(b"fixture", "tesseract", single_thread=True)
            launch.assert_called_once()

    def test_calculator_thread_limit_preserves_input_validation(self):
        with patch("operator_core.desktop.subprocess.run") as launch:
            with self.assertRaises(OperatorError):
                ocr_png(b"fixture", "tesseract", "--invalid", single_thread=True)
            launch.assert_not_called()

    def test_doctor_reports_standard_install_without_executing(self):
        self.put(self.standard)
        result = resolve_tesseract(windows=True, environ=self.env)
        with patch("operator_core.doctor.discover_tesseract", return_value=result), \
             patch("operator_core.doctor.discover_path", return_value=None):
            engine = Engine(self.root / "workspace")
            observed = inspect_dependencies(engine)
            self.assertTrue(observed["tesseract_available"])
            self.assertFalse(observed["tesseract_on_path"])
            self.assertEqual(observed["tesseract_discovery"], "standard_install")
            self.assertEqual(engine.history(), [])
