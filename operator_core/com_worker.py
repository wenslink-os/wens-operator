"""COM lifetime for Windows dashboard background jobs."""
from contextlib import contextmanager
import ctypes
import sys


def _ole():
    return ctypes.WinDLL("ole32", use_last_error=True)


def _check(name, hr):
    if hr < 0:
        raise RuntimeError(f"{name} failed (HRESULT 0x{hr & 0xffffffff:08X})")


@contextmanager
def mta_worker():
    if sys.platform != "win32":
        yield
        return
    ole = _ole()
    ole.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    ole.CoInitializeEx.restype = ctypes.c_long
    ole.CoUninitialize.argtypes = []
    ole.CoUninitialize.restype = None
    _check("CoInitializeEx", ole.CoInitializeEx(None, 0))
    try:
        yield
    finally:
        ole.CoUninitialize()


@contextmanager
def keep_mta_alive():
    """Preserve process-wide UIA singleton apartment between GUI jobs."""
    if sys.platform != "win32":
        yield
        return
    ole = _ole()
    ole.CoIncrementMTAUsage.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
    ole.CoIncrementMTAUsage.restype = ctypes.c_long
    ole.CoDecrementMTAUsage.argtypes = [ctypes.c_void_p]
    ole.CoDecrementMTAUsage.restype = ctypes.c_long
    cookie = ctypes.c_void_p()
    _check("CoIncrementMTAUsage", ole.CoIncrementMTAUsage(ctypes.byref(cookie)))
    try:
        yield
    finally:
        _check("CoDecrementMTAUsage", ole.CoDecrementMTAUsage(cookie))
