"""Cross-process file locking (fcntl on POSIX, msvcrt on Windows)."""
import os
import time

from .common import FSError

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None


class FileLock:
    """Non-blocking (or short-timeout) advisory lock backed by a lock file.

    Exclusive locks are used for writes; shared locks for concurrent reads.
    A lock file whose modification time is older than `stale_after` seconds
    is considered abandoned by a timed-out holder and is removed.
    """

    def __init__(self, path, shared=False, timeout=0.0, stale_after=60.0):
        self.path = path
        self.shared = shared
        self.timeout = timeout
        self.stale_after = stale_after
        self._fd = None

    def _try_lock_once(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            if fcntl is not None:
                op = (fcntl.LOCK_SH if self.shared else fcntl.LOCK_EX) | fcntl.LOCK_NB
                fcntl.flock(fd, op)
            elif msvcrt is not None:
                if os.fstat(fd).st_size == 0:
                    os.write(fd, b"\0")
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:  # pragma: no cover
                raise OSError("no file locking facility available")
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

    def acquire(self):
        if self._fd is not None:
            return True
        deadline = time.monotonic() + max(0.0, float(self.timeout))
        stale_checked = False
        while True:
            if self._try_lock_once():
                return True
            if not stale_checked and self._is_stale():
                stale_checked = True
                try:
                    os.remove(self.path)
                except OSError:
                    pass
                continue
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)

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
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None


def run_locked(lock_path, func, timeout=5.0):
    """Run func while holding an exclusive lock; raise FSError if busy."""
    lock = FileLock(lock_path, shared=False, timeout=timeout)
    if not lock.acquire():
        raise FSError("System is busy, please retry later.")
    try:
        return func()
    finally:
        lock.release()
