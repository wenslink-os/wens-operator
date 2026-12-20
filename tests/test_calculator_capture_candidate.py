"""Synthetic checks for lossless capture encoding and scoped UIA queries."""
import io
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from operator_core.core import OperatorError
from operator_core.desktop import CalculatorOCRReuse, WindowsBackend, encode_capture_png
from operator_core.native import NativeState, query_calculator
from test_native import WIN, element


class CaptureEncodingTests(unittest.TestCase):
    def setUp(self):
        try:
            from PIL import Image, ImageDraw
        except ImportError:
            self.skipTest("Pillow not installed")
        self.Image = Image
        self.image = Image.new("RGB", (500, 450), (33, 89, 144))
        ImageDraw.Draw(self.image).rectangle((21, 13, 213, 80), fill=(220, 10, 100))

    def test_full_pixel_equality_and_deterministic_bytes(self):
        original = encode_capture_png(self.image)
        fast = encode_capture_png(self.image, calculator_fast=True)
        with self.Image.open(io.BytesIO(original)) as a, self.Image.open(io.BytesIO(fast)) as b:
            self.assertEqual((a.mode, a.size, a.tobytes()), (b.mode, b.size, b.tobytes()))
            self.assertEqual(b.tobytes(), self.image.tobytes())
        self.assertEqual(fast, encode_capture_png(self.image, calculator_fast=True))
        self.image.putpixel((0, 0), (0, 1, 2))
        self.assertNotEqual(fast, encode_capture_png(self.image, calculator_fast=True))

    def test_oversize_fast_encoding_falls_back_to_default(self):
        original = encode_capture_png(self.image)
        with patch.object(CalculatorOCRReuse, "MAX_BYTES", 1):
            self.assertEqual(encode_capture_png(self.image, calculator_fast=True), original)

    def test_non_rgb_default_encoding_unchanged(self):
        rgba = self.image.convert("RGBA")
        self.assertEqual(encode_capture_png(rgba, calculator_fast=True), encode_capture_png(rgba))

    def test_backend_uses_fresh_grabs_and_scope_is_calculator_only(self):
        backend = WindowsBackend.__new__(WindowsBackend)
        backend.grab = Mock(return_value=self.image)
        normal = backend.capture_png(WIN)
        backend._calculator_fast_capture = True
        fast = backend.capture_png(WIN)
        other = replace(WIN, executable="notepad.exe", title="Notepad", hosted_pid=None, hosted_package=None)
        self.assertEqual(backend.capture_png(other), normal)
        self.assertEqual(fast, encode_capture_png(self.image, calculator_fast=True))
        self.assertEqual(backend.grab.call_count, 3)

    def test_geometry_mismatch_still_rejected(self):
        backend = WindowsBackend.__new__(WindowsBackend)
        backend._calculator_fast_capture = True
        backend.grab = Mock(return_value=self.Image.new("RGB", (1, 1)))
        with self.assertRaisesRegex(OperatorError, "Capture scale mismatch"):
            backend.capture_png(WIN)


class ProcessPrefilterTests(unittest.TestCase):
    def make_root(self, returned):
        factory = Mock()
        root = factory.return_value.window.return_value.wrapper_object.return_value
        root.descendants.side_effect = returned
        return factory, root

    def test_prefilter_and_local_ownership_checks_equivalent(self):
        good = element("num7Button", 90, (110, 60, 130, 80))
        bad = element("num8Button", 91, (140, 60, 160, 80))
        hidden = element("num9Button", 90, (140, 60, 160, 80), visible=False)
        disabled = element("num6Button", 90, (140, 60, 160, 80), enabled=False)
        outside = element("num5Button", 90, (1, 2, 3, 4))
        text = element("CalculatorResults", 90, (110, 60, 130, 80), "Display is 78")
        unrelated = element("CalculatorResults", 91, (110, 60, 130, 80), "Display is 99")
        results = [[good, bad, hidden, disabled, outside], [text, unrelated]]
        old, old_root = self.make_root(results)
        new, root = self.make_root(results)
        baseline = query_calculator(WIN, old)
        state = query_calculator(WIN, new, process_prefilter=True)
        self.assertEqual(state, baseline)
        self.assertEqual([b.digit for b in state.buttons], ["7"])
        self.assertEqual(state.display, "78")
        self.assertEqual([c.kwargs for c in root.descendants.call_args_list],
                         [{"control_type": "Button", "process": 90}, {"control_type": "Text", "process": 90}])
        self.assertEqual([c.kwargs for c in old_root.descendants.call_args_list],
                         [{"control_type": "Button"}, {"control_type": "Text"}])

    def test_prefilter_does_not_collapse_ambiguous_controls_or_display(self):
        button = element("num7Button", 90, (110, 60, 130, 80))
        text = element("CalculatorResults", 90, (110, 60, 130, 80), "Display is 78")
        factory, _ = self.make_root([[button, button], [text, text]])
        state = query_calculator(WIN, factory, process_prefilter=True)
        self.assertEqual(len(state.buttons), 2)
        self.assertIsNone(state.display)

    def test_prefilter_error_does_not_retry_unfiltered(self):
        factory, root = self.make_root(RuntimeError("provider failure"))
        self.assertEqual(query_calculator(WIN, factory, process_prefilter=True).status, "uia_unavailable")
        root.descendants.assert_called_once_with(control_type="Button", process=90)

    def test_prefilter_unhosted_uses_calculator_pid(self):
        direct = replace(WIN, executable="calculatorapp.exe", hosted_pid=None, hosted_package=None)
        factory, root = self.make_root([[], []])
        query_calculator(direct, factory, process_prefilter=True)
        self.assertEqual([c.kwargs["process"] for c in root.descendants.call_args_list], [20, 20])

    def test_unapproved_host_is_not_queried(self):
        generic = replace(WIN, hosted_pid=None, hosted_package=None)
        factory = Mock()
        self.assertEqual(query_calculator(generic, factory, process_prefilter=True).status, "not_applicable")
        factory.assert_not_called()

    def test_observe_requests_filter_only_when_enabled(self):
        backend = WindowsBackend.__new__(WindowsBackend)
        backend.current = Mock(return_value=WIN)
        backend.capture_png = Mock(return_value=b"fixture")
        backend.tesseract, backend.language = "tesseract", "eng"
        with patch("operator_core.desktop.ocr_png", return_value=()), patch(
                "operator_core.desktop.query_calculator", return_value=NativeState()) as query:
            backend.observe()
            query.assert_called_once_with(WIN)
            query.reset_mock()
            backend._calculator_process_prefilter = True
            backend.observe()
            query.assert_called_once_with(WIN, process_prefilter=True)
