"""Cross-platform file locking used for inter-process synchronization.

Lock files live in temp/locks/. On POSIX systems fcntl.flock is used
(shared locks for reads, exclusive locks for writes). On Windows msvcrt
locking is used (always exclusive). Exclusive locks older than the
operation timeout are treated as stale and broken automatically.
"""

import json
import os
import time

from distributed_fs.errors import DFSError
from distributed_fs.settings import LOCK_DIR

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None

DEFAULT_STALE_AFTER = 30.0


class LockError(DFSError):
    """Raised when a lock cannot be obtained in time."""


def _safe_name(name):
    return "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in name)


class FileLock:
    """A named lock usable as a context manager."""

    def __init__(self, name, exclusive=True, wait=1.0, stale_after=DEFAULT_STALE_AFTER):
        self.name = name
        self.path = os.path.join(LOCK_DIR, _safe_name(name) + ".lock")
        self.exclusive = exclusive
        self.wait = max(0.0, float(wait))
        self.stale_after = float(stale_after)
        self._fd = None

    def acquire(self):
        """Try to acquire the lock, waiting up to self.wait seconds."""
        deadline = time.monotonic() + self.wait
        while True:
            if self._try_lock():
                return True
            if self.exclusive and self._break_if_stale():
                continue
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)

    def _try_lock(self):
        os.makedirs(LOCK_DIR, exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            if fcntl is not None:
                mode = fcntl.LOCK_EX if self.exclusive else fcntl.LOCK_SH
                fcntl.flock(fd, mode | fcntl.LOCK_NB)
            else:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError:
            os.close(fd)
            return False
        self._fd = fd
        if self.exclusive:
            try:
                info = json.dumps({
                    "resource": self.name,
                    "pid": os.getpid(),
                    "acquired_at": time.time(),
                }).encode("utf-8")
                os.ftruncate(fd, 0)
                os.lseek(fd, 0, os.SEEK_SET)
                os.write(fd, info)
            except OSError:
                pass
        return True

    def _break_if_stale(self):
        """Remove the lock file if it has exceeded the operation timeout."""
        try:
            age = time.time() - os.stat(self.path).st_mtime
        except OSError:
            return False
        if age < self.stale_after:
            return False
        try:
            os.remove(self.path)
        except OSError:
            return False
        return True

    def release(self):
        fd, self._fd = self._fd, None
        if fd is None:
            return
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_UN)
            else:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        finally:
            os.close(fd)

    def __enter__(self):
        if not self.acquire():
            raise LockError("System is busy, please retry later.")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
