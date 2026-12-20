"""Exact-byte OCR memoization tests, not a live Windows UI benchmark."""
import tempfile
from dataclasses import replace
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from operator_core.core import OperatorError
from operator_core.desktop import CalculatorOCRReuse, WindowsBackend, Window, Word
from operator_core.native import NativeState
from operator_core.ocr_runtime import OCRRuntime
from operator_core.tasks import screen

WIN = Window(1, 2, "Calculator", "calculatorapp.exe", (0, 0, 200, 200))
WORDS = (Word("7", (0, 0, 10, 10), ("1",) * 4),)


class CalculatorOCRReuseTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.binary = Path(folder.name) / "tesseract.exe"
        self.binary.write_bytes(b"synthetic file")
        self.resolver = patch("operator_core.desktop.resolve_tesseract",
                              return_value=OCRRuntime(self.binary, "explicit"))
        self.resolve = self.resolver.start()
        self.addCleanup(self.resolver.stop)
        self.mock = patch("operator_core.desktop.ocr_png", return_value=WORDS)
        self.ocr = self.mock.start()
        self.addCleanup(self.mock.stop)
        self.cache = CalculatorOCRReuse()

    def test_exact_bytes_single_use(self):
        for _ in range(3):
            self.assertEqual(self.cache.recognize(WIN, b"same", "tesseract", "eng"), WORDS)
        self.assertEqual(self.resolve.call_count, 3)
        self.assertEqual(self.ocr.call_count, 2)
        self.assertEqual(self.cache.stats(), {"full_ocr_calls": 2, "exact_image_ocr_reuses": 1})

    def test_calculator_policy_applies_to_fresh_ocr_only(self):
        self.cache.recognize(WIN, b"same", "tesseract", "eng")
        self.cache.recognize(WIN, b"same", "tesseract", "eng")
        self.ocr.assert_called_once_with(b"same", str(self.binary), "eng", single_thread=True)
        self.assertEqual(self.cache.hits, 1)

    def test_thread_limit_preserved_for_oversize_but_not_noncalculator(self):
        other = replace(WIN, executable="notepad.exe", title="Notepad")
        self.cache.recognize(other, b"same", "tesseract", "eng")
        self.ocr.assert_called_once_with(b"same", "tesseract", "eng")
        self.ocr.reset_mock()
        with patch.object(CalculatorOCRReuse, "MAX_BYTES", 1):
            self.cache.recognize(WIN, b"same", "tesseract", "eng")
        self.ocr.assert_called_once_with(b"same", "tesseract", "eng", single_thread=True)
        self.ocr.reset_mock()
        with patch.object(CalculatorOCRReuse, "MAX_RUNTIME_BYTES", 1):
            self.cache.recognize(WIN, b"same", "tesseract", "eng")
        self.ocr.assert_called_once_with(b"same", str(self.binary), "eng", single_thread=True)
        self.assertEqual(self.cache.hits, 0)

    def test_different_image_window_or_language_requires_ocr(self):
        for window, image, language in (
            (WIN, b"a", "eng"),
            (WIN, b"b", "eng"),
            (replace(WIN, handle=3), b"b", "eng"),
            (replace(WIN, handle=3), b"b", "eng+deu"),
        ):
            self.cache.recognize(window, image, "tesseract", language)
        self.assertEqual(self.ocr.call_count, 4)
        self.assertEqual(self.cache.hits, 0)

    def test_binary_change_and_missing_runtime_refuse_reuse(self):
        # Force identical file metadata to model a same-size Windows rewrite.
        metadata = CalculatorOCRReuse._runtime_metadata(self.binary)
        self.assertEqual(len(b"synthetic file"), len(b"changed length"))
        with patch.object(CalculatorOCRReuse, "_runtime_metadata", return_value=metadata):
            self.cache.recognize(WIN, b"same", "tesseract", "eng")
            self.binary.write_bytes(b"changed length")
            self.cache.recognize(WIN, b"same", "tesseract", "eng")
        self.assertEqual(self.ocr.call_count, 2)
        self.resolve.side_effect = OperatorError("Missing runtime")
        with self.assertRaises(OperatorError):
            self.cache.recognize(WIN, b"same", "tesseract", "eng")
        self.resolve.side_effect = None
        self.cache.recognize(WIN, b"same", "tesseract", "eng")
        self.assertEqual(self.ocr.call_count, 3)

    def test_same_metadata_change_during_ocr_refused(self):
        metadata = CalculatorOCRReuse._runtime_metadata(self.binary)
        def mutate(*args, **kwargs):
            self.binary.write_bytes(b"changed length")
            return WORDS
        self.ocr.side_effect = mutate
        with patch.object(CalculatorOCRReuse, "_runtime_metadata", return_value=metadata):
            with self.assertRaisesRegex(OperatorError, "runtime changed"):
                self.cache.recognize(WIN, b"same", "tesseract", "eng")
        self.ocr.side_effect = None
        self.cache.recognize(WIN, b"same", "tesseract", "eng")
        self.assertEqual(self.ocr.call_count, 2)
        self.assertEqual(self.cache.hits, 0)

    def test_oversize_runtime_disables_reuse_not_ocr(self):
        with patch.object(CalculatorOCRReuse, "MAX_RUNTIME_BYTES", 1):
            for _ in range(2):
                self.cache.recognize(WIN, b"same", "tesseract", "eng")
        self.assertEqual(self.ocr.call_count, 2)
        self.assertEqual(self.cache.hits, 0)

    def test_cache_invalidated_on_click_even_cancelled(self):
        self.cache.recognize(WIN, b"same", "tesseract", "eng")
        backend = WindowsBackend.__new__(WindowsBackend)
        backend._calculator_ocr_reuse = self.cache
        backend.current = Mock(return_value=replace(WIN, handle=7))
        with self.assertRaises(OperatorError):
            backend.click(WIN, 10, 10)
        self.cache.recognize(WIN, b"same", "tesseract", "eng")
        self.assertEqual(self.ocr.call_count, 2)

    def test_capture_and_uia_are_fresh_on_hit_and_conflict_stops(self):
        backend = WindowsBackend.__new__(WindowsBackend)
        backend._calculator_ocr_reuse = self.cache
        backend.tesseract, backend.language = "tesseract", "eng"
        backend.current = Mock(return_value=WIN)
        backend.capture_png = Mock(return_value=b"same")
        states = [NativeState("observed", (), "7", (0, 0, 50, 50)),
                  NativeState("observed", (), "8", (0, 0, 50, 50))]
        with patch("operator_core.desktop.query_calculator", side_effect=states) as query:
            first = backend.observe()
            second = backend.observe()
        self.assertEqual(backend.capture_png.call_count, 2)
        self.assertEqual(query.call_count, 2)
        self.assertEqual(backend.current.call_count, 4)
        self.assertEqual(self.ocr.call_count, 1)
        self.assertEqual(screen(first), ("7", "uia+ocr"))
        with self.assertRaises(OperatorError):
            screen(second)

    def test_foreground_change_invalidates_cache(self):
        backend = WindowsBackend.__new__(WindowsBackend)
        backend._calculator_ocr_reuse = self.cache
        backend.tesseract, backend.language = "tesseract", "eng"
        backend.capture_png = Mock(return_value=b"same")
        backend.current = Mock(side_effect=[WIN, replace(WIN, handle=7), WIN, WIN])
        with patch("operator_core.desktop.query_calculator", return_value=NativeState()):
            with self.assertRaises(OperatorError):
                backend.observe()
            backend.observe()
        self.assertEqual(self.ocr.call_count, 2)

    def test_notepad_and_oversize_never_cached(self):
        other = replace(WIN, executable="notepad.exe", title="Notepad")
        for window, data in ((other, b"same"), (WIN, b"x"*(self.cache.MAX_BYTES+1))):
            for _ in range(2):
                self.cache.recognize(window, data, "tesseract", "eng")
        self.assertEqual(self.ocr.call_count, 4)
        self.assertEqual(self.cache.hits, 0)
