"""Cross-platform file locking (fcntl on POSIX, msvcrt on Windows)."""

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
    """Non-blocking lock on a lock file with polling and stale-lock recovery.

    Shared locks allow concurrent readers. On platforms without shared lock
    support every lock is exclusive. A lock file whose modification time is
    older than stale_after seconds is considered abandoned and is removed.
    """

    def __init__(self, path, exclusive=True, stale_after=30.0):
        self.path = path
        self.exclusive = exclusive
        self.stale_after = float(stale_after)
        self._fd = None

    @property
    def locked(self):
        return self._fd is not None

    def acquire(self, timeout=2.0, poll_interval=0.05):
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        deadline = time.monotonic() + max(0.0, float(timeout))
        while True:
            if self._try_lock():
                return True
            if self._is_stale() and self._remove_stale():
                continue
            if time.monotonic() >= deadline:
                return False
            time.sleep(poll_interval)

    def release(self):
        fd = self._fd
        if fd is None:
            return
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

    def _try_lock(self):
        try:
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        except OSError:
            return False
        try:
            if fcntl is not None:
                mode = fcntl.LOCK_EX if self.exclusive else fcntl.LOCK_SH
                fcntl.flock(fd, mode | fcntl.LOCK_NB)
            elif msvcrt is not None:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError:
            os.close(fd)
            return False
        self._fd = fd
        try:
            os.utime(self.path, None)
        except OSError:
            pass
        return True

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.stale_after

    def _remove_stale(self):
        try:
            os.remove(self.path)
            return True
        except OSError:
            return False
