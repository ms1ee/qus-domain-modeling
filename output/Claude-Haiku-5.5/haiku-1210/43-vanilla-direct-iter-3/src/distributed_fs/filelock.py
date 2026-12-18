"""Cross-platform, non-blocking file locks with stale-lock recovery."""
import os
import time

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None
    import msvcrt


class FileLock:
    """Advisory lock backed by a lock file.

    Exclusive locks allow a single writer; shared locks allow several readers
    at the same time (on Windows shared locks degrade to exclusive locks).
    A lock file whose modification time is older than ``stale_after`` seconds
    belongs to an operation that has exceeded its timeout, so it is removed
    and the lock is taken over.
    """

    def __init__(self, path, stale_after=30.0, shared=False):
        self.path = path
        self.stale_after = float(stale_after)
        self.shared = bool(shared)
        self._fd = None

    def held(self):
        return self._fd is not None

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to ``wait`` seconds.

        Returns True when the lock is held, False otherwise.
        """
        deadline = time.monotonic() + max(0.0, float(wait))
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        while True:
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
            if self._try_lock(fd):
                self._fd = fd
                try:
                    os.utime(self.path, None)  # record acquisition time
                except OSError:
                    pass
                return True
            os.close(fd)
            if self._is_stale() and self._break_stale():
                continue
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self._fd is None:
            return
        fd, self._fd = self._fd, None
        try:
            self._unlock(fd)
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

    def _unlock(self, fd):
        if fcntl is not None:
            fcntl.flock(fd, fcntl.LOCK_UN)
        else:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.stale_after

    def _break_stale(self):
        try:
            os.remove(self.path)
            return True
        except OSError:
            return False
