"""Cross-platform inter-process file locks with timeout-based stale release."""
import os
import re
import time

from distributed_fs.config import LOCKS_DIR, OPERATION_TIMEOUT
from distributed_fs.errors import LockBusyError

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None

_SAFE_CHARS = re.compile(r"[^A-Za-z0-9_.-]")


def lock_path(resource):
    return os.path.join(LOCKS_DIR, _SAFE_CHARS.sub("_", resource) + ".lock")


def _try_lock(fd):
    try:
        if fcntl is not None:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:  # pragma: no cover - Windows
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        return True
    except OSError:
        return False


def _unlock(fd):
    try:
        if fcntl is not None:
            fcntl.flock(fd, fcntl.LOCK_UN)
        else:  # pragma: no cover - Windows
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    except OSError:
        pass


class FileLock:
    """Exclusive inter-process lock identified by a resource name.

    If the lock file has not been refreshed for longer than ``timeout``
    seconds, the holder is considered timed out and the lock is released.
    """

    def __init__(self, resource, timeout=OPERATION_TIMEOUT, wait=True):
        self.resource = resource
        self.timeout = timeout
        self.wait = wait
        self.path = lock_path(resource)
        self._fd = None

    def acquire(self):
        os.makedirs(LOCKS_DIR, exist_ok=True)
        deadline = time.time() + (self.timeout if self.wait else 0)
        while True:
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
            if _try_lock(fd):
                self._fd = fd
                try:
                    os.ftruncate(fd, 0)
                    os.write(fd, f"{os.getpid()} {time.time()}".encode("utf-8"))
                except OSError:
                    pass
                return True
            os.close(fd)

            try:
                age = time.time() - os.path.getmtime(self.path)
            except OSError:
                age = 0.0
            if age > self.timeout:
                try:
                    os.remove(self.path)
                    continue  # recreate a fresh lock file and retry at once
                except OSError:
                    pass

            if time.time() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self._fd is not None:
            _unlock(self._fd)
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None

    def __enter__(self):
        if not self.acquire():
            raise LockBusyError(f"Resource is busy: {self.resource}")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
