"""Cross-platform file locks (fcntl on POSIX, msvcrt on Windows).

Lock files are identified by resource name and live in temp/locks/.
A lock whose holder has not refreshed it within the operation timeout is
considered stale and is removed automatically.
"""

import json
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


class LockTimeoutError(Exception):
    """Raised when a lock cannot be acquired in time."""


def _try_lock(fd, shared):
    try:
        if fcntl is not None:
            flags = (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB
            fcntl.flock(fd, flags)
        elif msvcrt is not None:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        return True
    except OSError:
        return False


def _unlock(fd):
    try:
        if fcntl is not None:
            fcntl.flock(fd, fcntl.LOCK_UN)
        elif msvcrt is not None:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    except OSError:
        pass


class FileLock:
    """Inter-process lock usable as a context manager.

    stale_timeout: seconds after which an unrefreshed lock file is considered stale.
    timeout: seconds to wait for the lock before giving up.
    shared: request a shared (read) lock instead of an exclusive (write) lock.
    """

    def __init__(self, path, stale_timeout=30.0, timeout=2.0, shared=False):
        self.path = path
        self.stale_timeout = float(stale_timeout)
        self.timeout = float(timeout)
        self.shared = shared
        self._fd = None

    def acquire(self):
        if self._fd is not None:
            return True
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        deadline = time.monotonic() + self.timeout
        while True:
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
            if _try_lock(fd, self.shared):
                self._fd = fd
                self._stamp()
                return True
            os.close(fd)
            if self._is_stale() and self._remove_stale():
                continue
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self._fd is None:
            return
        _unlock(self._fd)
        try:
            os.close(self._fd)
        except OSError:
            pass
        self._fd = None

    def _stamp(self):
        try:
            if self.shared:
                os.utime(self.path, None)
            else:
                payload = json.dumps({"pid": os.getpid(), "acquired": time.time()}).encode("utf-8")
                os.lseek(self._fd, 0, os.SEEK_SET)
                os.ftruncate(self._fd, 0)
                os.write(self._fd, payload)
        except OSError:
            pass

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.stale_timeout

    def _remove_stale(self):
        try:
            os.unlink(self.path)
            return True
        except OSError:
            return False

    def __enter__(self):
        if not self.acquire():
            raise LockTimeoutError("Lock busy: " + self.path)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
