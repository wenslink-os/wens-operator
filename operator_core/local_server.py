"""Explicitly owned, authenticated loopback llama.cpp process."""
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

from .core import OperatorError
from .planner import NoRedirect
from .resources import memory_available

MIB = 1024**2
PROFILES = {
    "low-ram": {"context": 1024, "threads": 4, "gpu_layers": 0},
    "cpu": {"context": 2048, "threads": 6, "gpu_layers": 0},
    "gpu": {"context": 2048, "threads": 4, "gpu_layers": 99},
}


def configuration(executable, model, mode):
    if mode not in PROFILES:
        raise OperatorError("Choose low-ram, cpu or gpu mode.")
    exe, gguf = Path(executable), Path(model)
    if (not exe.is_absolute() or exe.name.casefold() not in ("llama-server.exe", "llama-server")
            or not exe.is_file() or exe.is_symlink()):
        raise OperatorError("Select a trusted llama-server executable by absolute path.")
    if (not gguf.is_absolute() or gguf.suffix.casefold() != ".gguf" or
            not gguf.is_file() or gguf.is_symlink()):
        raise OperatorError("Select a trusted local GGUF file by absolute path.")
    with gguf.open("rb") as f:
        if f.read(4) != b"GGUF":
            raise OperatorError("Invalid GGUF file header.")
    free, _ = memory_available()
    minimum = gguf.stat().st_size + 768 * MIB
    if free is not None and free < minimum:
        raise OperatorError("Insufficient available system RAM for conservative model budget.")
    return exe.resolve(), gguf.resolve(), PROFILES[mode], minimum


def _port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _request(port, path, key=None, data=None):
    headers = {"Authorization": "Bearer " + key} if key else {}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, headers=headers)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(req, timeout=2) as response:
        raw = response.read(65537)
        if len(raw) > 65536:
            raise OperatorError("Managed server returned an oversized response.")
        return json.loads(raw)


# The external process is trusted, not sandboxed. Avoid passing unrelated API
# credentials through ambient environment variables and use a minimal PATH.
def runtime_environment(exe, key):
    allowed={"SYSTEMROOT","WINDIR","SYSTEMDRIVE","TEMP","TMP","TMPDIR",
             "USERPROFILE","LOCALAPPDATA","APPDATA","PROGRAMDATA","HOME",
             "LANG","LC_ALL","COMSPEC","NUMBER_OF_PROCESSORS"}
    env={k:v for k,v in os.environ.items() if k.upper() in allowed}
    if sys.platform=="win32":
        base=Path(os.environ.get("SystemRoot") or os.environ.get("WINDIR") or r"C:\Windows")
        env["PATH"]=os.pathsep.join((str(exe.parent),str(base/"System32"),str(base)))
    else:
        env["PATH"]=os.pathsep.join((str(exe.parent),"/usr/bin","/bin"))
    env["LLAMA_API_KEY"]=key
    return env


def _launch(args, exe, env):
    options=dict(cwd=str(exe.parent), env=env, shell=False,
                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                 creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    # Frozen Windows applications must not pass their private DLL lookup directory
    # to the separately installed llama.cpp runtime.
    if sys.platform=="win32" and getattr(sys,"frozen",False):
        import ctypes
        private=Path(sys._MEIPASS).resolve()
        if "PATH" in env:
            env["PATH"]=os.pathsep.join(part for part in env["PATH"].split(os.pathsep)
                if part and not Path(part).resolve().is_relative_to(private))
        setter=ctypes.windll.kernel32.SetDllDirectoryW
        if not setter(None):
            raise OperatorError("Cannot reset frozen runtime DLL directory.")
        try:
            return subprocess.Popen(args, **options)
        finally:
            setter(str(private))
    return subprocess.Popen(args, **options)


class ManagedServer:
    """Only terminates the process it started. Never adopts an existing listener."""
    def __init__(self):
        self.process = None
        self.port = None
        self.key = None
        self.profile = None

    def active(self):
        return self.process is not None and self.process.poll() is None

    def start(self, executable, model, mode="low-ram", *, stop=None, timeout=120):
        if self.active():
            raise OperatorError("Stop the managed server before starting another.")
        self.stop()
        exe, gguf, profile, minimum = configuration(executable, model, mode)
        port, key = _port(), secrets.token_urlsafe(32)
        # Keep credentials out of command line, receipts and persisted settings.
        env = runtime_environment(exe,key)
        args = [str(exe), "-m", str(gguf), "--host", "127.0.0.1", "--port", str(port),
                "--alias", "local", "-c", str(profile["context"]), "-t", str(profile["threads"]),
                "-ngl", str(profile["gpu_layers"]), "--parallel", "1"]
        if stop is not None and stop.is_set():
            raise OperatorError("Managed server start cancelled.")
        try:
            self.process = _launch(args,exe,env)
            self.port, self.key, self.profile = port, key, mode
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if stop is not None and stop.is_set():
                    raise OperatorError("Managed server start cancelled.")
                if not self.active():
                    raise OperatorError("Managed server exited. Check runtime build, RAM and model.")
                try:
                    if _request(port, "/health").get("status") == "ok":
                        # Refuse a server that accepts unauthenticated inference.
                        try:
                            _request(port, "/v1/chat/completions", data=b"{}")
                        except urllib.error.HTTPError as exc:
                            if exc.code != 401:
                                raise OperatorError("Managed server authentication not verified.") from exc
                        else:
                            raise OperatorError("Managed server authentication not verified.")
                        models = _request(port, "/v1/models", key)
                        if not any(m.get("id") == "local" for m in models.get("data", [])):
                            raise OperatorError("Managed model identity could not be confirmed.")
                        if not self.active():
                            raise OperatorError("Managed server exited during initialization.")
                        return {"status":"ready", "port":port, "model":"local", "profile":mode,
                                "minimum_ram_bytes":minimum, "authenticated":True,
                                "gpu_offload":"requested_not_verified" if mode=="gpu" else "disabled"}
                except (OSError, ValueError):
                    pass
                time.sleep(0.25)
            raise OperatorError("Managed server startup timed out.")
        except BaseException:
            self.stop()
            raise

    def stop(self):
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        self.process, self.port, self.key, self.profile = None, None, None, None
        return {"status":"stopped"}
