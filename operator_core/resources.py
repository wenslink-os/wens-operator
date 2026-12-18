"""Offline system metrics using only the Python standard library."""
import os
import shutil
import sys


def memory_available():
    try:
        if sys.platform == "win32":
            import ctypes
            class Memory(ctypes.Structure):
                _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
                    (name, ctypes.c_uint64) for name in
                    ("total", "available", "page_total", "page_available", "virtual_total",
                     "virtual_available", "extended_available")]
            value = Memory()
            value.length = ctypes.sizeof(value)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(value)):
                return int(value.available), int(value.total)
        elif sys.platform.startswith("linux"):
            with open("/proc/meminfo", encoding="ascii") as f:
                fields = {line.split(":")[0]: line.split(":")[1].strip().split()[0]
                          for line in f if ":" in line}
            return int(fields["MemAvailable"]) * 1024, int(fields["MemTotal"]) * 1024
    except (OSError, ValueError, KeyError, AttributeError):
        pass
    return None, None


def snapshot(root):
    free, total = memory_available()
    disk = shutil.disk_usage(root)
    return {"status": "observed", "platform": sys.platform, "logical_cpus": os.cpu_count(),
            "available_ram_bytes": free, "total_ram_bytes": total,
            "workspace_disk_free_bytes": disk.free, "workspace_disk_total_bytes": disk.total,
            "local_model_memory_guard": "unknown" if free is None else
            ("low" if free < 512 * 1024 ** 2 else "not_low")}
