"""Minimal Win32 pointer and printable character input, used by guarded backend."""
import ctypes as c
import time

from .core import OperatorError

DWORD = c.c_uint32
LONG = c.c_int32
WORD = c.c_uint16
ULONG_PTR = c.c_size_t


class Point(c.Structure):
    _fields_ = [("x", LONG), ("y", LONG)]


class MouseInput(c.Structure):
    _fields_ = [("dx", LONG), ("dy", LONG), ("mouseData", DWORD), ("dwFlags", DWORD),
                ("time", DWORD), ("dwExtraInfo", ULONG_PTR)]


class KeyInput(c.Structure):
    _fields_ = [("wVk", WORD), ("wScan", WORD), ("dwFlags", DWORD),
                ("time", DWORD), ("dwExtraInfo", ULONG_PTR)]


class HardwareInput(c.Structure):
    _fields_ = [("uMsg", DWORD), ("wParamL", WORD), ("wParamH", WORD)]


class InputData(c.Union):
    _fields_ = [("mi", MouseInput), ("ki", KeyInput), ("hi", HardwareInput)]


class Input(c.Structure):
    _fields_ = [("type", DWORD), ("data", InputData)]


class WindowsInput:
    """Call only from WindowsBackend after its exact foreground checks."""
    def __init__(self, user, sleep=time.sleep):
        self.user, self.sleep = user, sleep
        user.GetSystemMetrics.argtypes = [c.c_int]
        user.GetSystemMetrics.restype = c.c_int
        user.GetCursorPos.argtypes = [c.POINTER(Point)]
        user.GetCursorPos.restype = c.c_int
        user.SetCursorPos.argtypes = [c.c_int, c.c_int]
        user.SetCursorPos.restype = c.c_int
        user.SendInput.argtypes = [c.c_uint, c.POINTER(Input), c.c_int]
        user.SendInput.restype = c.c_uint

    def size(self):
        width, height = self.user.GetSystemMetrics(0), self.user.GetSystemMetrics(1)
        if width < 2 or height < 2:
            raise OperatorError("Primary screen dimensions unavailable.")
        return width, height

    def position(self):
        p = Point()
        if not self.user.GetCursorPos(c.byref(p)):
            raise OperatorError("Cannot read cursor position.")
        return p.x, p.y

    def _failsafe(self):
        x, y = self.position()
        w, h = self.size()
        if (x, y) in ((0, 0), (0, h-1), (w-1, 0), (w-1, h-1)):
            raise OperatorError("Screen-corner emergency stop.")

    def moveTo(self, x, y, duration=0.15):
        self._failsafe()
        w, h = self.size()
        if not (0 <= x < w and 0 <= y < h):
            raise OperatorError("Target outside primary screen.")
        if not self.user.SetCursorPos(x, y):
            raise OperatorError("Pointer movement failed.")
        self.sleep(duration)
        self._failsafe()

    def _pair(self, down, up):
        self._failsafe()
        events = (Input * 2)(down, up)
        count = self.user.SendInput(2, events, c.sizeof(Input))
        if count != 2:
            # If the OS reports only the press, attempt release once to avoid
            # a stuck button/key. Never repeat the press or claim success.
            if count == 1:
                self.user.SendInput(1, c.byref(up), c.sizeof(Input))
            raise OperatorError("Input dispatch incomplete; review current state.")

    def click(self):
        down = Input(0, InputData(mi=MouseInput(0, 0, 0, 0x0002, 0, 0)))
        up = Input(0, InputData(mi=MouseInput(0, 0, 0, 0x0004, 0, 0)))
        self._pair(down, up)
        self.sleep(0.1)

    def write(self, character, interval=0.02):
        if len(character) != 1 or not 32 <= ord(character) <= 126:
            raise OperatorError("Only one printable ASCII character is supported.")
        # KEYEVENTF_UNICODE and KEYEVENTF_KEYUP; independent of keyboard layout.
        down = Input(1, InputData(ki=KeyInput(0, ord(character), 0x0004, 0, 0)))
        up = Input(1, InputData(ki=KeyInput(0, ord(character), 0x0006, 0, 0)))
        self._pair(down, up)
        self.sleep(interval)
