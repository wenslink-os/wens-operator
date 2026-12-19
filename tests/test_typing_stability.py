import hashlib
import ctypes as c
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from operator_core.core import OperatorError
from operator_core.desktop import DesktopOperator, Frame, Window, WindowsBackend, Word

WINDOW = Window(1, 10, "QA - Notepad", "notepad.exe", (0, 0, 300, 200))
FOCUS = (11, 12, 10)
BASE = b"base-png"
HASH = hashlib.sha256(BASE).hexdigest()


def setup_backend(captures):
    backend = WindowsBackend.__new__(WindowsBackend)
    backend.current = Mock(return_value=WINDOW)
    backend.keyboard_focus = Mock(return_value=FOCUS)
    backend.capture_png = Mock(side_effect=captures)
    return backend


class TypingStabilityTests(unittest.TestCase):
    def test_blink_exact_snapshot_returns(self):
        backend = setup_backend([b"blink", BASE, b"blink", BASE, BASE])
        self.assertEqual(backend.confirm_typing(Frame(WINDOW, HASH, (), focus=FOCUS), sleep=lambda _: None)[1], 5)

    def test_alternating_never_accepted(self):
        backend = setup_backend([BASE, b"blink"] * 10)
        with self.assertRaisesRegex(OperatorError, "Target unstable"):
            backend.confirm_typing(Frame(WINDOW, HASH, (), focus=FOCUS), sleep=lambda _: None)
        self.assertEqual(backend.capture_png.call_count, 20)

    def test_two_matching_but_changed_pixels_refused(self):
        backend = setup_backend([b"other"] * 20)
        with self.assertRaisesRegex(OperatorError, "Target unstable"):
            backend.confirm_typing(Frame(WINDOW, HASH, (), focus=FOCUS), sleep=lambda _: None)

    def test_keyboard_focus_change_cancels(self):
        backend = setup_backend([BASE, BASE])
        backend.keyboard_focus.side_effect = [FOCUS, (99, 12, 10)]
        with self.assertRaisesRegex(OperatorError, "focus changed"):
            backend.confirm_typing(Frame(WINDOW, HASH, (), focus=FOCUS), sleep=lambda _: None)
        self.assertEqual(backend.capture_png.call_count, 1)

    def test_missing_focus_cancels(self):
        backend = setup_backend([BASE])
        with self.assertRaisesRegex(OperatorError, "not recorded"):
            backend.confirm_typing(Frame(WINDOW, HASH, ()), sleep=lambda _: None)
        backend.capture_png.assert_not_called()

    def test_native_flow_uses_sample_gate_then_dispatch_once(self):
        backend = setup_backend([b"blink", BASE, BASE])
        baseline = Frame(WINDOW, HASH, (), focus=FOCUS)
        final = Frame(WINDOW, "new", (Word("Hello", (1, 2, 30, 15), ("1", "1", "1", "1")),))
        backend.observe = Mock(side_effect=[baseline, final])
        backend.type_text = Mock()
        result = DesktopOperator(backend, sleep=lambda _: None).perform("type", "Hello", "Hello", True)
        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["evidence"]["stability_samples"], 3)
        self.assertEqual(result["evidence"]["keyboard_focus_guard"], "matched")
        backend.type_text.assert_called_once_with(WINDOW, "Hello", expected_focus=FOCUS)
        self.assertEqual(backend.observe.call_count, 2)

    def test_native_flow_no_dispatch_when_capture_unstable(self):
        backend = setup_backend([b"other"] * 20)
        backend.observe = Mock(return_value=Frame(WINDOW, HASH, (), focus=FOCUS))
        backend.type_text = Mock()
        with self.assertRaisesRegex(OperatorError, "Target unstable"):
            DesktopOperator(backend, sleep=lambda _: None).perform("type", "Hello", "Hello", True)
        backend.type_text.assert_not_called()

    def test_focus_changes_between_characters(self):
        backend = setup_backend([])
        backend.pointer = Mock()
        backend.keyboard_focus.side_effect = [FOCUS, FOCUS, (99, 12, 10)]
        with self.assertRaisesRegex(OperatorError, "partial input possible"):
            backend.type_text(WINDOW, "ab", expected_focus=FOCUS)
        backend.pointer.write.assert_called_once_with("a", interval=0.02)


class FocusInfo(c.Structure):
    _fields_ = [("cbSize", c.c_uint32), ("flags", c.c_uint32),
                ("hwndActive", c.c_void_p), ("hwndFocus", c.c_void_p),
                ("hwndMenuOwner", c.c_void_p), ("hwndMoveSize", c.c_void_p),
                ("hwndCapture", c.c_void_p)]


class KeyboardFocusTests(unittest.TestCase):
    def setup_focus(self, flags=0, focus_pid=10, child=True, active=1, focus=11, capture=0):
        backend = WindowsBackend.__new__(WindowsBackend)
        backend.wt = SimpleNamespace(DWORD=c.c_uint32)
        backend.gui_info = FocusInfo
        backend.user = Mock()
        backend.user.GetForegroundWindow.return_value = 1
        def process(hwnd, ptr):
            c.cast(ptr, c.POINTER(c.c_uint32)).contents.value = 10 if hwnd == 1 else focus_pid
            return 12
        def gui_info(thread, ptr):
            info = c.cast(ptr, c.POINTER(FocusInfo)).contents
            self.assertEqual(info.cbSize, c.sizeof(FocusInfo))
            self.assertEqual(thread, 0)
            info.flags, info.hwndActive, info.hwndFocus = flags, active, focus
            info.hwndCapture = capture
            return 1
        backend.user.GetWindowThreadProcessId.side_effect = process
        backend.user.GetGUIThreadInfo.side_effect = gui_info
        backend.user.IsChild.return_value = child
        return backend

    def test_native_focus_in_target_process(self):
        self.assertEqual(self.setup_focus(flags=1).keyboard_focus(WINDOW), FOCUS)

    def test_popup_and_foreign_process_refused(self):
        for backend in (self.setup_focus(flags=4), self.setup_focus(focus_pid=99),
                        self.setup_focus(child=False)):
            with self.assertRaises(OperatorError):
                backend.keyboard_focus(WINDOW)

    def test_missing_hwnd_uses_only_positive_editor_identity(self):
        for active, focus in ((1, 0), (0, 0), (1, 1)):
            backend = self.setup_focus(active=active, focus=focus)
            with patch("operator_core.desktop.notepad_editor_focus", return_value=(42, 12)):
                native = (1, 12, 10) if focus == 1 else (0, 0, 0)
                self.assertEqual(backend.keyboard_focus(WINDOW), (0, 10, active, *native, 42, 12))
            with patch("operator_core.desktop.notepad_editor_focus", return_value=None):
                with self.assertRaisesRegex(OperatorError, "editor focus"):
                    backend.keyboard_focus(WINDOW)

    def test_no_uia_fallback_for_unsafe_native_states(self):
        for backend in (self.setup_focus(flags=4, focus=0),
                        self.setup_focus(capture=88, focus=0),
                        self.setup_focus(active=99, focus=0),
                        self.setup_focus(focus_pid=99), self.setup_focus(child=False)):
            with patch("operator_core.desktop.notepad_editor_focus") as editor:
                with self.assertRaises(OperatorError):
                    backend.keyboard_focus(WINDOW)
                editor.assert_not_called()

    def test_no_uia_fallback_for_calculator(self):
        backend = self.setup_focus(focus=0)
        from dataclasses import replace
        with patch("operator_core.desktop.notepad_editor_focus") as editor:
            with self.assertRaises(OperatorError):
                backend.keyboard_focus(replace(WINDOW, executable="calc.exe"))
            editor.assert_not_called()

    def test_foreground_changes_while_uia_is_read(self):
        backend = self.setup_focus(focus=0)
        def change(window):
            backend.user.GetForegroundWindow.return_value = 99
            return (42, 12)
        with patch("operator_core.desktop.notepad_editor_focus", side_effect=change):
            with self.assertRaisesRegex(OperatorError, "foreground"):
                backend.keyboard_focus(WINDOW)

    def test_failed_native_api_does_not_fallback(self):
        backend = self.setup_focus(focus=0)
        backend.user.GetGUIThreadInfo.side_effect = None
        backend.user.GetGUIThreadInfo.return_value = 0
        with patch("operator_core.desktop.notepad_editor_focus") as editor:
            with self.assertRaisesRegex(OperatorError, "thread"):
                backend.keyboard_focus(WINDOW)
            editor.assert_not_called()

    def test_uia_runtime_id_change_stops_before_second_character(self):
        backend = self.setup_focus(focus=0)
        backend.current = Mock(return_value=WINDOW)
        backend.pointer = Mock()
        with patch("operator_core.desktop.notepad_editor_focus", side_effect=[(42,), (42,), (43,)]):
            with self.assertRaisesRegex(OperatorError, "partial input possible"):
                backend.type_text(WINDOW, "ab", expected_focus=(0, 10, 1, 0, 0, 0, 42))
        backend.pointer.write.assert_called_once_with("a", interval=0.02)
