"""Inter-process file lock: fcntl on POSIX, msvcrt on Windows.

Locks are lock files in temp/. A lock whose file has not been touched for
longer than the stale timeout is considered expired and is released by
removing the lock file (the operation timeout mechanism).
"""
import os
import time

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None


class FileLock:
    POLL_INTERVAL = 0.05

    def __init__(self, path, shared=False, timeout=0.0, stale_timeout=60.0):
        self.path = path
        # Shared locks need fcntl; msvcrt only offers exclusive byte-range locks.
        self.shared = bool(shared) and fcntl is not None
        self.timeout = max(0.0, float(timeout))
        self.stale_timeout = float(stale_timeout)
        self._fd = None

    @property
    def locked(self):
        return self._fd is not None

    def acquire(self):
        """Try to acquire the lock, waiting up to `timeout` seconds."""
        if self._fd is not None:
            return True
        deadline = time.monotonic() + self.timeout
        while True:
            if self._try_lock():
                return True
            if self._break_stale():
                continue
            if time.monotonic() >= deadline:
                return False
            time.sleep(self.POLL_INTERVAL)

    def release(self):
        if self._fd is None:
            return
        fd = self._fd
        self._fd = None
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_UN)
            elif msvcrt is not None:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        finally:
            os.close(fd)

    def __enter__(self):
        if not self.acquire():
            raise BlockingIOError(f"Lock is busy: {self.path}")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False

    def _try_lock(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            if fcntl is not None:
                operation = fcntl.LOCK_SH if self.shared else fcntl.LOCK_EX
                fcntl.flock(fd, operation | fcntl.LOCK_NB)
            elif msvcrt is not None:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError:
            os.close(fd)
            return False
        self._fd = fd
        try:
            os.utime(self.path, None)  # record acquisition time for timeout checks
        except OSError:
            pass
        return True

    def _break_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        if age < self.stale_timeout:
            return False
        try:
            os.remove(self.path)
            return True
        except OSError:
            return False
