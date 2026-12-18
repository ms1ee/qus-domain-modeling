"""Cross-platform file locking with stale-lock detection.

On POSIX systems fcntl.flock is used (shared and exclusive locks).
On Windows msvcrt.locking is used (exclusive locks only; shared requests
are treated as non-blocking no-ops so concurrent reads still work).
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


class LockBusyError(Exception):
    """Raised when a lock cannot be acquired within the allowed wait."""


class FileLock:
    """A lock backed by a file, usable as a context manager.

    shared:  True for read (shared) locks, False for write (exclusive) locks.
    timeout: operation timeout in seconds. A lock file older than this is
             considered stale (its holder is presumed dead or stuck) and is
             removed automatically.
    wait:    if True, keep retrying until the timeout; if False, try once
             (after a possible stale-lock break) and fail immediately.
    """

    def __init__(self, path, shared=False, timeout=30.0, wait=False):
        self.path = path
        self.shared = shared
        self.timeout = float(timeout)
        self.wait = wait
        self._fd = None

    def __enter__(self):
        return self.acquire()

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False

    def _try_lock(self, fd):
        if fcntl is not None:
            op = (fcntl.LOCK_SH if self.shared else fcntl.LOCK_EX) | fcntl.LOCK_NB
            try:
                fcntl.flock(fd, op)
                return True
            except OSError:
                return False
        if msvcrt is not None:
            if self.shared:
                return True
            try:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                return True
            except OSError:
                return False
        return True  # No locking primitive available on this platform.

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _break_stale(self):
        try:
            os.remove(self.path)
            return True
        except OSError:
            return False

    def acquire(self):
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        deadline = time.monotonic() + (self.timeout if self.wait else 0.0)
        broke_stale = False
        while True:
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
            if self._try_lock(fd):
                self._fd = fd
                try:
                    os.utime(self.path, None)
                except OSError:
                    pass
                return self
            os.close(fd)
            if not broke_stale and self._is_stale():
                broke_stale = self._break_stale()
                if broke_stale:
                    continue
            if time.monotonic() >= deadline:
                raise LockBusyError("Lock is busy: %s" % self.path)
            time.sleep(0.05)

    def release(self):
        fd = self._fd
        if fd is None:
            return
        self._fd = None
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_UN)
            elif msvcrt is not None and not self.shared:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        finally:
            os.close(fd)
