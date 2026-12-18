"""Cross-platform inter-process file locks (fcntl on POSIX, msvcrt on Windows)."""

import os
import time

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None

if fcntl is None:  # Windows
    import msvcrt


class LockBusyError(Exception):
    """Raised when a lock cannot be obtained within the requested timeout."""


class FileLock:
    """A non-reentrant lock backed by an OS-level file lock.

    shared=True requests a shared (read) lock where the platform supports it.
    Locks older than stale_after seconds (by the lock file's modification
    time) are considered abandoned and are broken.
    """

    POLL_INTERVAL = 0.05

    def __init__(self, lock_path, shared=False, timeout=0.0, stale_after=None):
        self.lock_path = lock_path
        self.shared = shared
        self.timeout = max(0.0, float(timeout))
        self.stale_after = stale_after
        self._fd = None

    def _try_lock_once(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.lock_path)), exist_ok=True)
        fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            if fcntl is not None:
                mode = fcntl.LOCK_SH if self.shared else fcntl.LOCK_EX
                fcntl.flock(fd, mode | fcntl.LOCK_NB)
            else:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError:
            os.close(fd)
            return False
        self._fd = fd
        if not self.shared:
            try:
                os.utime(self.lock_path, None)
            except OSError:
                pass
        return True

    def _break_stale(self):
        if not self.stale_after:
            return False
        try:
            age = time.time() - os.path.getmtime(self.lock_path)
        except OSError:
            return False
        if age <= self.stale_after:
            return False
        try:
            os.remove(self.lock_path)
        except OSError:
            return False
        return True

    def acquire(self):
        deadline = time.monotonic() + self.timeout
        while True:
            if self._try_lock_once():
                return self
            if self._break_stale():
                continue
            if time.monotonic() >= deadline:
                raise LockBusyError(f"lock is busy: {self.lock_path}")
            time.sleep(self.POLL_INTERVAL)

    def release(self):
        if self._fd is None:
            return
        try:
            if fcntl is not None:
                fcntl.flock(self._fd, fcntl.LOCK_UN)
            else:
                os.lseek(self._fd, 0, os.SEEK_SET)
                msvcrt.locking(self._fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        finally:
            os.close(self._fd)
            self._fd = None

    def __enter__(self):
        return self.acquire()

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
