import ctypes
import unittest
from unittest.mock import Mock

from operator_core.core import OperatorError
from operator_core.windows_input import WindowsInput, Input, Point


class NativeInputTests(unittest.TestCase):
    def setUp(self):
        self.user = Mock()
        self.user.GetSystemMetrics.side_effect = lambda n: (1920, 1080)[n]
        self.user.GetCursorPos.side_effect = self.position
        self.user.SendInput.return_value = 2
        self.user.SetCursorPos.return_value = 1
        self.coords = (100, 200)
        self.pointer = WindowsInput(self.user, sleep=lambda _: None)

    def position(self, ptr):
        p = ctypes.cast(ptr, ctypes.POINTER(Point)).contents
        p.x, p.y = self.coords
        return 1

    def test_abi_and_mouse_pair(self):
        self.assertEqual(ctypes.sizeof(Input), 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)
        self.pointer.click()
        count, events, size = self.user.SendInput.call_args.args
        self.assertEqual((count, size), (2, ctypes.sizeof(Input)))
        self.assertEqual([e.data.mi.dwFlags for e in events], [2, 4])

    def test_keyboard_unicode_pair(self):
        self.pointer.write("W")
        _, events, _ = self.user.SendInput.call_args.args
        self.assertEqual([e.data.ki.wScan for e in events], [87, 87])
        self.assertEqual([e.data.ki.dwFlags for e in events], [4, 6])
        with self.assertRaises(OperatorError):
            self.pointer.write("\n")

    def test_corner_stops_before_dispatch(self):
        self.coords = (1919, 1079)
        with self.assertRaises(OperatorError):
            self.pointer.click()
        self.user.SendInput.assert_not_called()

    def test_partial_input_releases_without_resending_press(self):
        self.user.SendInput.side_effect = [1, 1]
        with self.assertRaises(OperatorError):
            self.pointer.write("a")
        self.assertEqual([call.args[0] for call in self.user.SendInput.call_args_list], [2, 1])

    def test_bounds_checked(self):
        with self.assertRaises(OperatorError):
            self.pointer.moveTo(1920, 100)
        self.user.SetCursorPos.assert_not_called()
