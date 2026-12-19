import hashlib
import io
import unittest
from unittest.mock import Mock, patch

from operator_core.core import OperatorError
from operator_core.desktop import DesktopOperator, Frame, Window, Word, WindowsBackend, caret_like_delta

WINDOW = Window(1, 10, "QA - Notepad", "notepad.exe", (0, 0, 300, 200))
FOCUS = (11, 12, 10)


def make_png(rect=None):
    from PIL import Image, ImageDraw
    image = Image.new("RGB", (300, 200), "white")
    if rect:
        ImageDraw.Draw(image).rectangle(rect, fill="black")
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()


def setup_backend(captures):
    b = WindowsBackend.__new__(WindowsBackend)
    b.current = Mock(return_value=WINDOW)
    b.keyboard_focus = Mock(return_value=FOCUS)
    b.capture_png = Mock(side_effect=captures)
    b.tesseract, b.language = "tesseract", "eng"
    return b


class CaretRebaselineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import PIL
        except ImportError:
            raise unittest.SkipTest("Optional Pillow not installed")
        cls.visible = make_png((20, 113, 20, 134))
        cls.hidden = make_png()
        cls.baseline = Frame(WINDOW, hashlib.sha256(cls.visible).hexdigest(), (), focus=FOCUS,
                             typing_png=cls.visible)

    def test_user_trace_22_pixel_transition(self):
        self.assertTrue(caret_like_delta(self.visible, self.hidden))
        backend = setup_backend([self.visible, self.hidden, self.hidden, self.hidden, self.hidden])
        with patch("operator_core.desktop.ocr_png", return_value=()) as ocr:
            confirmed, samples, refreshed = backend.confirm_typing(self.baseline, sleep=lambda _: None)
        self.assertTrue(refreshed)
        self.assertEqual(samples, 5)
        self.assertEqual(confirmed.digest, hashlib.sha256(self.hidden).hexdigest())
        ocr.assert_called_once_with(self.hidden, "tesseract", "eng")

    def test_wide_or_disconnected_changes_refused(self):
        for candidate in (make_png((20, 113, 25, 134)), make_png((150, 150, 150, 171))):
            self.assertFalse(caret_like_delta(self.visible, candidate))
            backend = setup_backend([candidate] * 20)
            with patch("operator_core.desktop.ocr_png") as ocr:
                with self.assertRaisesRegex(OperatorError, "Target unstable"):
                    backend.confirm_typing(self.baseline, sleep=lambda _: None)
                ocr.assert_not_called()

    def test_rebaseline_is_not_allowed_for_other_apps(self):
        window = Window(1, 10, "Calculator", "calc.exe", WINDOW.bounds)
        frame = Frame(window, self.baseline.digest, (), focus=FOCUS, typing_png=self.visible)
        backend = setup_backend([self.hidden] * 20)
        backend.current.return_value = window
        with patch("operator_core.desktop.ocr_png") as ocr:
            with self.assertRaisesRegex(OperatorError, "Target unstable"):
                backend.confirm_typing(frame, sleep=lambda _: None)
            ocr.assert_not_called()

    def test_changed_ocr_cancels_before_input(self):
        backend = setup_backend([self.hidden, self.hidden])
        backend.observe = Mock(return_value=self.baseline)
        backend.type_text = Mock()
        with patch("operator_core.desktop.ocr_png", return_value=(Word("New", (1, 1, 30, 15), ("1",)*4),)):
            with self.assertRaisesRegex(OperatorError, "OCR content changed"):
                DesktopOperator(backend, sleep=lambda _: None).perform("type", "Hello", "Hello", True)
        backend.type_text.assert_not_called()

    def test_no_exact_pair_after_re_review(self):
        third = make_png((120, 10, 120, 31))
        backend = setup_backend([self.hidden, self.hidden] + [third, self.hidden] * 10)
        with patch("operator_core.desktop.ocr_png", return_value=()) as ocr:
            with self.assertRaisesRegex(OperatorError, "Target unstable"):
                backend.confirm_typing(self.baseline, sleep=lambda _: None)
        ocr.assert_called_once()

    def test_focus_changes_during_alternate_ocr(self):
        backend = setup_backend([self.hidden, self.hidden])
        def changed(*args):
            backend.keyboard_focus.return_value = (99, 12, 10)
            return ()
        with patch("operator_core.desktop.ocr_png", side_effect=changed):
            with self.assertRaisesRegex(OperatorError, "focus changed"):
                backend.confirm_typing(self.baseline, sleep=lambda _: None)

    def test_verified_flow_uses_confirmed_hash_and_single_dispatch(self):
        backend = setup_backend([self.visible, self.hidden, self.hidden, self.hidden, self.hidden])
        after = Frame(WINDOW, "final", (Word("Hello", (1, 1, 30, 15), ("1",)*4),))
        backend.observe = Mock(side_effect=[self.baseline, after])
        backend.type_text = Mock()
        with patch("operator_core.desktop.ocr_png", return_value=()):
            result = DesktopOperator(backend, sleep=lambda _: None).perform("type", "Hello", "Hello", True)
        self.assertEqual(result["status"], "verified")
        backend.type_text.assert_called_once_with(WINDOW, "Hello", expected_focus=FOCUS)
        self.assertEqual(result["evidence"]["baseline_sha256"], self.baseline.digest)
        self.assertEqual(result["evidence"]["before_sha256"], hashlib.sha256(self.hidden).hexdigest())
        self.assertTrue(result["evidence"]["stability_refreshed"])
