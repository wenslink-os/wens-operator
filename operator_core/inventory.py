"""Read-only visible-window inventory. Never reads control text or sends input."""
import ctypes
from ctypes import wintypes as wt
import sys
from .core import OperatorError


def visible_apps():
    if sys.platform!="win32":
        raise OperatorError("Visible application inventory requires Windows.")
    user=ctypes.WinDLL("user32",use_last_error=True)
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    callback_type=ctypes.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)
    user.EnumWindows.argtypes=[callback_type,wt.LPARAM]
    user.EnumWindows.restype=wt.BOOL
    user.IsWindowVisible.argtypes=[wt.HWND]
    user.IsWindowVisible.restype=wt.BOOL
    user.GetWindowTextW.argtypes=[wt.HWND,wt.LPWSTR,ctypes.c_int]
    user.GetWindowTextW.restype=ctypes.c_int
    user.GetWindowThreadProcessId.argtypes=[wt.HWND,ctypes.POINTER(wt.DWORD)]
    kernel.OpenProcess.argtypes=[wt.DWORD,wt.BOOL,wt.DWORD]
    kernel.OpenProcess.restype=wt.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes=[wt.HANDLE,wt.DWORD,wt.LPWSTR,ctypes.POINTER(wt.DWORD)]
    kernel.CloseHandle.argtypes=[wt.HANDLE]
    results=[]
    truncated=False
    @callback_type
    def visit(hwnd,_):
        nonlocal truncated
        if not user.IsWindowVisible(hwnd):
            return True
        title=ctypes.create_unicode_buffer(513)
        if not user.GetWindowTextW(hwnd,title,len(title)):
            return True
        if len(results)>=200:
            truncated=True
            return True
        pid=wt.DWORD()
        user.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
        executable="unknown"
        handle=kernel.OpenProcess(0x1000,False,pid.value)
        if handle:
            try:
                size=wt.DWORD(32768)
                path=ctypes.create_unicode_buffer(size.value)
                if kernel.QueryFullProcessImageNameW(handle,0,path,ctypes.byref(size)):
                    executable=path.value.rsplit("\\",1)[-1]
            finally:
                kernel.CloseHandle(handle)
        # Do not retain document title, path, or PID in receipts.
        results.append(executable)
        return True
    if not user.EnumWindows(visit,0):
        raise OperatorError("Window enumeration failed.")
    return {"applications":sorted(set(results),key=str.casefold),"visible_windows":len(results),"truncated":truncated}


def installed_apps():
    """Current-user Start menu catalog, not a complete software inventory."""
    import json
    import os
    from pathlib import Path
    import subprocess
    if sys.platform != "win32":
        raise OperatorError("Installed app discovery requires Windows.")
    root = Path(os.environ.get("SystemRoot") or r"C:\Windows")
    binary = root / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if not root.is_absolute() or not binary.is_file():
        raise OperatorError("Windows PowerShell executable missing.")
    # Fixed script, no user input or arbitrary command execution. UTF-8 output.
    script = ("$ErrorActionPreference='Stop';"
              "[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false);"
              "@(Get-StartApps | Select-Object -First 501 Name,AppID) | ConvertTo-Json -Compress")
    try:
        result = subprocess.run([str(binary), "-NoProfile", "-NonInteractive", "-Command", script],
                                capture_output=True, timeout=25, check=True, shell=False,
                                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0), cwd=str(binary.parent))
        if len(result.stdout)>2*1024*1024:
            raise OperatorError("Application inventory exceeded its output limit.")
        raw = json.loads(result.stdout.decode("utf-8-sig")) if result.stdout.strip() else []
        if isinstance(raw,dict):
            raw=[raw]
        if not isinstance(raw,list):
            raise ValueError("Invalid app data.")
        rows=[]
        for item in raw[:500]:
            if not isinstance(item,dict) or not all(isinstance(item.get(k),str) for k in ("Name","AppID")):
                raise ValueError("Invalid app data.")
            rows.append({k.lower():"".join(c for c in item[k][:512] if c.isprintable()) for k in ("Name","AppID")})
        return {"applications":sorted(rows,key=lambda r:(r["name"].casefold(),r["appid"])),
                "truncated":len(raw)>500,"scope":"current-user Start menu apps"}
    except (OSError,subprocess.SubprocessError,ValueError,UnicodeError) as exc:
        raise OperatorError("Installed app discovery failed or timed out.") from exc
