"""Cross-platform inter-process file locks (fcntl on POSIX, msvcrt on Windows).

On Windows no real shared lock is available, so shared requests are treated
as exclusive requests.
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


class LockTimeout(Exception):
    """Raised when a lock cannot be acquired within the timeout."""


class FileLock:
    """Non-blocking polling lock backed by a lock file.

    A lock file whose modification time is older than ``stale_after`` seconds
    while someone else holds it is considered abandoned (operation timeout)
    and is removed so that other processes can proceed.
    """

    def __init__(self, lock_path, timeout=30.0, stale_after=30.0, shared=False, poll_interval=0.05):
        self.lock_path = os.path.abspath(lock_path)
        self.timeout = float(timeout)
        self.stale_after = float(stale_after)
        self.shared = bool(shared)
        self.poll_interval = poll_interval
        self._fd = None

    @property
    def locked(self):
        return self._fd is not None

    def acquire(self):
        """Try to acquire the lock within the timeout. Returns True on success."""
        if self._fd is not None:
            return True
        deadline = time.monotonic() + self.timeout
        while True:
            if self._try_lock():
                return True
            if self._break_if_stale():
                continue
            if time.monotonic() >= deadline:
                return False
            time.sleep(self.poll_interval)

    def _try_lock(self):
        os.makedirs(os.path.dirname(self.lock_path), exist_ok=True)
        fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            if fcntl is not None:
                operation = (fcntl.LOCK_SH if self.shared else fcntl.LOCK_EX) | fcntl.LOCK_NB
                fcntl.flock(fd, operation)
            elif msvcrt is not None:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                raise OSError("No file locking facility available")
        except OSError:
            os.close(fd)
            return False
        self._fd = fd
        try:
            os.utime(self.lock_path, None)
        except OSError:
            pass
        return True

    def _break_if_stale(self):
        if self.stale_after <= 0:
            return False
        try:
            age = time.time() - os.path.getmtime(self.lock_path)
        except OSError:
            return False
        if age < self.stale_after:
            return False
        try:
            os.remove(self.lock_path)
            return True
        except OSError:
            return False

    def release(self):
        if self._fd is None:
            return
        try:
            if fcntl is not None:
                fcntl.flock(self._fd, fcntl.LOCK_UN)
            elif msvcrt is not None:
                os.lseek(self._fd, 0, os.SEEK_SET)
                msvcrt.locking(self._fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        finally:
            os.close(self._fd)
            self._fd = None

    def __enter__(self):
        if not self.acquire():
            raise LockTimeout(self.lock_path)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
