"""Inter-process resource locks.

On POSIX systems fcntl.flock is used; on Windows msvcrt.locking is used
(shared locks degrade to exclusive locks there). A lock whose holder has
exceeded the operation timeout is considered stale and its lock file is
removed so that another process can proceed.
"""
import os
import time

from .paths import LOCK_DIR, OPERATION_TIMEOUT

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None


def lock_path_for(resource):
    """Map a resource name to a lock file path inside temp/locks/."""
    safe = "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in resource)
    return os.path.join(LOCK_DIR, safe + ".lock")


class ResourceLock:
    """A non-blocking lock with optional waiting and stale-lock recovery."""

    POLL_INTERVAL = 0.05

    def __init__(self, resource, exclusive=True, wait=0.0, timeout=OPERATION_TIMEOUT):
        self.resource = resource
        self.path = lock_path_for(resource)
        self.exclusive = exclusive
        self.wait = float(wait)
        self.timeout = float(timeout)
        self._fd = None

    def acquire(self):
        """Try to acquire the lock, waiting up to `wait` seconds."""
        os.makedirs(LOCK_DIR, exist_ok=True)
        deadline = time.time() + self.wait
        while True:
            if self._try_acquire():
                return True
            if time.time() >= deadline:
                return False
            time.sleep(self.POLL_INTERVAL)

    def release(self):
        """Release the lock. The lock file itself is kept to avoid races."""
        fd, self._fd = self._fd, None
        if fd is None:
            return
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

    def _try_acquire(self):
        try:
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        except OSError:
            return False
        if self._lock_fd(fd):
            self._fd = fd
            self._stamp(fd)
            return True
        os.close(fd)
        if self._is_stale():
            try:
                os.remove(self.path)
            except OSError:
                pass
        return False

    def _lock_fd(self, fd):
        try:
            if fcntl is not None:
                flags = fcntl.LOCK_EX if self.exclusive else fcntl.LOCK_SH
                fcntl.flock(fd, flags | fcntl.LOCK_NB)
            elif msvcrt is not None:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False

    @staticmethod
    def _stamp(fd):
        """Record the acquisition time so that other processes can detect staleness."""
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            os.ftruncate(fd, 0)
            os.write(fd, f"{time.time():.6f}".encode("ascii"))
        except OSError:
            pass

    def _is_stale(self):
        try:
            with open(self.path, "rb") as handle:
                stamp = float(handle.read(64).decode("ascii").strip())
        except (OSError, ValueError, UnicodeDecodeError):
            try:
                stamp = os.path.getmtime(self.path)
            except OSError:
                return False
        return (time.time() - stamp) > self.timeout
