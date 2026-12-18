"""Cross-platform advisory file locks (fcntl on POSIX, msvcrt on Windows).

Locks are identified by lock files. A lock file whose modification time is
older than the timeout is considered stale and is removed automatically.
"""
import os
import time

from distributed_fs.errors import FSError

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

if fcntl is None:  # pragma: no cover - Windows
    import msvcrt


class FileLock:
    def __init__(self, path, timeout=60.0):
        self.path = path
        self.timeout = float(timeout)
        self._fd = None

    @property
    def held(self):
        return self._fd is not None

    def _try_lock(self, fd, shared):
        try:
            if fcntl is not None:
                mode = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
                fcntl.flock(fd, mode | fcntl.LOCK_NB)
            else:  # pragma: no cover - Windows has no shared lock here
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False

    def _unlock(self, fd):
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_UN)
            else:  # pragma: no cover - Windows
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass

    def _stamp(self, fd):
        """Record the acquisition time in the lock file (updates its mtime)."""
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            os.write(fd, repr(time.time()).encode("ascii"))
        except OSError:
            pass

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def acquire(self, shared=False, wait=0.0):
        """Try to take the lock. Waits up to `wait` seconds. Returns True on success."""
        deadline = time.monotonic() + max(0.0, float(wait))
        while True:
            directory = os.path.dirname(self.path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
            if self._try_lock(fd, shared):
                self._fd = fd
                self._stamp(fd)
                return True
            os.close(fd)
            if self._is_stale():
                try:
                    os.remove(self.path)
                    continue
                except OSError:
                    pass
            if time.monotonic() >= deadline:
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
        if not self.acquire(wait=self.timeout):
            raise FSError("Resource is busy. Please retry later.")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
