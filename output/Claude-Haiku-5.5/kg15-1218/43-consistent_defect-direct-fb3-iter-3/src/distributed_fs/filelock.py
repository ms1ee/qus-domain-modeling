"""Cross-platform file locking (fcntl on POSIX, msvcrt on Windows).

Exclusive locks are used for writes and shared locks for reads. A lock file
whose modification time is older than the operation timeout is considered
stale; it is removed so that a new operation can proceed.
"""

import os
import time

from distributed_fs.errors import LockBusyError

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None


class FileLock:
    """A lock identified by a lock file path."""

    def __init__(self, path, exclusive=True, wait=0.5, stale_after=60.0):
        self.path = path
        self.exclusive = exclusive
        self.wait = float(wait)
        self.stale_after = float(stale_after)
        self._fd = None

    def _try_lock(self, fd):
        if fcntl is not None:
            mode = fcntl.LOCK_EX if self.exclusive else fcntl.LOCK_SH
            try:
                fcntl.flock(fd, mode | fcntl.LOCK_NB)
                return True
            except OSError:
                return False
        if msvcrt is not None:
            # Windows has no shared byte-range lock here; treat all locks as exclusive.
            try:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                return True
            except OSError:
                return False
        return True

    def _unlock(self, fd):
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_UN)
            elif msvcrt is not None:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.stale_after

    def acquire(self):
        """Try to acquire the lock, waiting up to ``wait`` seconds. Returns bool."""
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        deadline = time.time() + self.wait
        broke_stale = False
        while True:
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
            if self._try_lock(fd):
                self._fd = fd
                try:
                    os.utime(self.path)  # records acquisition time for timeout checks
                except OSError:
                    pass
                return True
            os.close(fd)
            if not broke_stale and self._is_stale():
                # Operation exceeded the timeout: release the stale lock file.
                broke_stale = True
                try:
                    os.remove(self.path)
                except OSError:
                    pass
                continue
            if time.time() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self._fd is None:
            return
        self._unlock(self._fd)
        try:
            os.close(self._fd)
        finally:
            self._fd = None

    def __enter__(self):
        if not self.acquire():
            raise LockBusyError("Resource is locked by another process, please retry later.")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
