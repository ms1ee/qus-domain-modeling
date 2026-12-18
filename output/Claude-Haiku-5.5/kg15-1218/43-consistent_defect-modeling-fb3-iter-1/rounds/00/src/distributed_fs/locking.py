"""Cross-process file locking with stale-lock recovery (fcntl / msvcrt)."""

import json
import os
import time

from distributed_fs.errors import FSError

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None

_WIN_LOCK_OFFSET = 1 << 30


class FileLock:
    """Exclusive lock identified by a lock file path.

    The lock file records the holder's pid and acquisition time. If a lock
    is held for longer than ``timeout`` seconds it is considered stale and
    is forcibly released so other processes can proceed.
    """

    def __init__(self, path, timeout=60.0, wait=5.0):
        self.path = path
        self.timeout = float(timeout)
        self.wait = float(wait)
        self._fd = None

    def _open(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        return os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)

    def _lock_fd(self, fd):
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            else:
                os.lseek(fd, _WIN_LOCK_OFFSET, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False

    @staticmethod
    def _unlock_fd(fd):
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_UN)
            else:
                os.lseek(fd, _WIN_LOCK_OFFSET, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass

    def _is_stale(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.loads(handle.read() or "{}")
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict) or "acquired_at" not in data:
            return False
        try:
            acquired = float(data["acquired_at"])
        except (TypeError, ValueError):
            return False
        return time.time() - acquired > self.timeout

    def _claim(self, fd):
        self._fd = fd
        try:
            info = json.dumps({"pid": os.getpid(), "acquired_at": time.time()}).encode("utf-8")
            os.ftruncate(fd, 0)
            os.lseek(fd, 0, os.SEEK_SET)
            os.write(fd, info)
        except OSError:
            pass
        return True

    def try_acquire(self):
        """Try to acquire the lock once without blocking."""
        if self._fd is not None:
            return True
        fd = self._open()
        if self._lock_fd(fd):
            return self._claim(fd)
        os.close(fd)
        if self._is_stale():
            try:
                os.unlink(self.path)
            except OSError:
                return False
            fd = self._open()
            if self._lock_fd(fd):
                return self._claim(fd)
            os.close(fd)
        return False

    def acquire(self, wait=None):
        """Acquire the lock, retrying until ``wait`` seconds have passed."""
        wait = self.wait if wait is None else wait
        deadline = time.time() + wait
        while True:
            if self.try_acquire():
                return True
            if time.time() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self._fd is None:
            return
        self._unlock_fd(self._fd)
        try:
            os.close(self._fd)
        finally:
            self._fd = None

    def __enter__(self):
        if not self.acquire():
            raise FSError("Resource is busy, please retry later.")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
