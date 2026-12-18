"""Non-blocking cross-process workspace lock, released by the OS on exit."""
from contextlib import contextmanager
import os
from pathlib import Path
from .core import OperatorError

@contextmanager
def workspace_lock(root):
    path=Path(root)/"operator.lock"
    if path.is_symlink():
        raise OperatorError("Workspace lock symlink refused.")
    with path.open("a+b") as handle:
        if path.stat().st_size==0:
            handle.write(b"\0")
            handle.flush()
        handle.seek(0)
        try:
            if os.name=="nt":
                import msvcrt
                msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            raise OperatorError("Workspace is busy; retry after the other operation finishes.") from exc
        try:
            yield
        finally:
            handle.seek(0)
            if os.name=="nt":
                msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
            else:
                fcntl.flock(handle.fileno(),fcntl.LOCK_UN)
