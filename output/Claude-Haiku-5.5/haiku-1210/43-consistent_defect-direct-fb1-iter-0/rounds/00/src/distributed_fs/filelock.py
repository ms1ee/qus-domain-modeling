"""Inter-process file locks built on fcntl (POSIX) or msvcrt (Windows)."""

import os
import time

from distributed_fs.errors import FileBusyError

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None
    import msvcrt


class FileLock:
    """A lock on a lock file. Stale locks older than ``timeout`` are broken."""

    def __init__(self, lock_path, shared=False, timeout=60.0, blocking=True):
        self.lock_path = lock_path
        self.shared = shared
        self.timeout = float(timeout)
        self.blocking = blocking
        self._fd = None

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

    def _remove_if_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.lock_path)
            if age > self.timeout:
                os.remove(self.lock_path)
                return True
        except OSError:
            pass
        return False

    def acquire(self):
        """Acquire the lock. Raises FileBusyError if it cannot be obtained."""
        if self._fd is not None:
            raise RuntimeError("lock already held")
        os.makedirs(os.path.dirname(self.lock_path), exist_ok=True)
        deadline = time.monotonic() + self.timeout
        while True:
            fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o644)
            if self._try_lock(fd):
                self._fd = fd
                try:
                    os.utime(self.lock_path, None)
                except OSError:
                    pass
                return
            os.close(fd)
            if not self.blocking:
                raise FileBusyError("Resource is busy. Please retry later.")
            if time.monotonic() >= deadline:
                # Holder exceeded the operation timeout: release (break) the stale lock.
                if self._remove_if_stale():
                    deadline = time.monotonic() + self.timeout
                    continue
                raise FileBusyError("Resource is busy. Please retry later.")
            time.sleep(0.05)

    def release(self):
        fd, self._fd = self._fd, None
        if fd is None:
            return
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

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
