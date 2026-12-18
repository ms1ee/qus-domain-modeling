"""Cross-platform file lock (fcntl on POSIX, msvcrt on Windows).

Locks are held on a lock file. The operating system releases the lock
automatically when the holding process exits, so a crashed holder never
blocks other processes permanently. Acquisition waits at most ``timeout``
seconds. On Windows, shared locks fall back to exclusive locks.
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


class LockTimeout(RuntimeError):
    """Raised when a lock cannot be acquired within the timeout."""


class FileLock:
    """Context manager for an inter-process file lock."""

    def __init__(self, path, exclusive=True, timeout=0.0, poll_interval=0.05):
        self.path = path
        self.exclusive = bool(exclusive)
        self.timeout = max(0.0, float(timeout))
        self.poll_interval = poll_interval
        self._fd = None

    def acquire(self):
        """Try to acquire the lock; return True on success, False on timeout."""
        if self._fd is not None:
            return True
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        deadline = time.monotonic() + self.timeout
        while True:
            if self._try_lock(fd):
                self._fd = fd
                return True
            if time.monotonic() >= deadline:
                os.close(fd)
                return False
            time.sleep(self.poll_interval)

    def _try_lock(self, fd):
        try:
            if fcntl is not None:
                operation = fcntl.LOCK_EX if self.exclusive else fcntl.LOCK_SH
                fcntl.flock(fd, operation | fcntl.LOCK_NB)
            else:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False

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
        if not self.acquire():
            raise LockTimeout(f"Resource is busy: {os.path.basename(self.path)}")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
