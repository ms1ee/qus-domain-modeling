"""Cross-platform file based locks (fcntl on POSIX, msvcrt on Windows)."""
import os
import time

from distributed_fs.errors import FSError
from distributed_fs.paths import TEMP_DIR
from distributed_fs.utils import safe_name

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None

POLL_INTERVAL = 0.05


class FileLock:
    """A lock identified by a resource name, stored as a file in temp/.

    Locks held longer than the timeout are considered expired and their lock
    file is removed so that other processes can continue.
    """

    def __init__(self, resource, timeout=30.0, shared=False, lock_dir=TEMP_DIR):
        self.resource = resource
        self.timeout = float(timeout)
        self.shared = shared
        self.lock_dir = lock_dir
        self.path = os.path.join(lock_dir, f"{safe_name(resource)}.lock")
        self._fd = None

    def _try_lock(self):
        os.makedirs(self.lock_dir, exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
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
        try:
            os.utime(self.path, None)  # record acquisition time
        except OSError:
            pass
        return True

    def _expired(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        if age <= self.timeout:
            return False
        try:
            os.remove(self.path)
            return True
        except OSError:
            return False

    def acquire(self, wait=True):
        """Acquire the lock. If wait is False, make a single attempt."""
        deadline = time.time() + self.timeout
        while True:
            if self._try_lock():
                return True
            if self._expired():
                continue
            if not wait or time.time() >= deadline:
                return False
            time.sleep(POLL_INTERVAL)

    def release(self):
        """Release the lock if held."""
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
        if not self.acquire(wait=True):
            raise FSError(f"Resource is busy: {self.resource}")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
