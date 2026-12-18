"""Cross-platform advisory file locks stored in temp/.

Locks use fcntl.flock on POSIX and msvcrt.locking on Windows. A lock whose
lock file has not been touched for longer than the timeout is considered
stale (its holder exceeded the operation timeout) and is broken.
"""
import os
import re
import time

from .constants import DEFAULT_OPERATION_TIMEOUT, TEMP_DIR
from .errors import FSError

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None

_POLL_INTERVAL = 0.05
_UNSAFE_CHARS = re.compile(r"[^A-Za-z0-9_.-]")


class FileLock:
    """Inter-process lock identified by a resource name."""

    def __init__(self, resource, timeout=DEFAULT_OPERATION_TIMEOUT, shared=False):
        self.resource = resource
        self.timeout = timeout
        self.shared = shared
        self.path = os.path.join(TEMP_DIR, "lock_" + _UNSAFE_CHARS.sub("_", resource) + ".lock")
        self._fd = None

    def acquire(self, blocking=True):
        """Acquire the lock. Returns True on success, False on timeout."""
        if self._fd is not None:
            return True
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + (self.timeout if blocking else 0)
        while True:
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
            if self._try_lock(fd) and self._same_file(fd):
                self._fd = fd
                self._touch()
                return True
            os.close(fd)
            if self._is_stale():
                self._remove_path()
                continue
            if time.monotonic() >= deadline:
                return False
            time.sleep(_POLL_INTERVAL)

    def release(self):
        """Release the lock if held."""
        if self._fd is None:
            return
        fd = self._fd
        self._fd = None
        # Remove the path while still holding the lock so that no new locker
        # can attach to a file that is about to be released.
        self._remove_path()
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

    def _try_lock(self, fd):
        try:
            if fcntl is not None:
                mode = fcntl.LOCK_SH if self.shared else fcntl.LOCK_EX
                fcntl.flock(fd, mode | fcntl.LOCK_NB)
            else:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False

    def _same_file(self, fd):
        try:
            path_stat = os.stat(self.path)
        except OSError:
            return False
        fd_stat = os.fstat(fd)
        return path_stat.st_ino == fd_stat.st_ino and path_stat.st_dev == fd_stat.st_dev

    def _touch(self):
        try:
            os.utime(self.path, None)
        except OSError:
            pass

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _remove_path(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def __enter__(self):
        if not self.acquire():
            raise FSError(f"Timed out waiting for lock on {self.resource}.")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
