"""Cross-process resource locks backed by lock files in temp/.

Locks use fcntl.flock on POSIX and msvcrt.locking on Windows. A lock file whose
modification time (set when the lock was acquired) is older than the operation
timeout is considered abandoned and is removed so that another process can proceed.
"""

import os
import time

from distributed_fs.errors import FSError
from distributed_fs.paths import DEFAULT_OPERATION_TIMEOUT, TEMP_DIR
from distributed_fs.util import safe_lock_name

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None


def _try_lock(fd):
    try:
        if fcntl is not None:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        elif msvcrt is not None:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            raise FSError("No file locking mechanism is available on this platform.")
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


class ResourceLock:
    """Exclusive inter-process lock identified by a resource name."""

    def __init__(self, resource_name, timeout=DEFAULT_OPERATION_TIMEOUT):
        self.resource_name = resource_name
        self.timeout = timeout
        self.path = os.path.join(TEMP_DIR, safe_lock_name(resource_name) + ".lock")
        self.acquired_time = None
        self._fd = None

    def try_acquire(self):
        """Try once to take the lock. Breaks a stale (timed out) lock file if found."""
        if self._fd is not None:
            return True
        os.makedirs(TEMP_DIR, exist_ok=True)
        for attempt in range(2):
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
            if _try_lock(fd):
                self._fd = fd
                self.acquired_time = time.time()
                try:
                    os.utime(self.path, None)  # record acquisition time for timeout checks
                except OSError:
                    pass
                return True
            os.close(fd)
            if attempt == 0 and self._is_stale():
                self._break_stale()
            else:
                break
        return False

    def acquire_blocking(self, wait=None):
        """Retry acquisition until success or the wait time elapses."""
        wait = self.timeout if wait is None else wait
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
        _unlock(self._fd)
        try:
            os.close(self._fd)
        finally:
            self._fd = None

    def _is_stale(self):
        try:
            return time.time() - os.path.getmtime(self.path) > self.timeout
        except OSError:
            return False

    def _break_stale(self):
        try:
            os.remove(self.path)
        except OSError:
            pass
