"""Cross-platform inter-process file locks with timeout-based stale lock breaking."""
import os
import time

from distributed_fs import paths
from distributed_fs.errors import DFSError

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None


DEFAULT_BUSY_MESSAGE = "Resource is busy with another process. Please retry later."


class LockTimeout(DFSError):
    """Raised when a lock cannot be acquired within the requested wait time."""


def _safe_name(name):
    return "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in name)


class FileLock:
    """Lock identified by a resource name, stored under temp/locks/.

    Exclusive locks are used for writes; shared locks allow concurrent reads
    (shared mode is only available where fcntl is present; otherwise it falls
    back to exclusive). A lock file whose modification time is older than
    ``lock_timeout`` seconds is considered abandoned and is removed.
    """

    def __init__(self, name, wait=0.0, shared=False, lock_timeout=60.0, message=None):
        os.makedirs(paths.LOCKS_DIR, exist_ok=True)
        self.name = name
        self.path = os.path.join(paths.LOCKS_DIR, _safe_name(name) + ".lock")
        self.wait = float(wait)
        self.shared = bool(shared) and fcntl is not None
        self.lock_timeout = float(lock_timeout)
        self.message = message
        self._fd = None

    def _try_lock(self, fd):
        try:
            if fcntl is not None:
                flag = fcntl.LOCK_SH if self.shared else fcntl.LOCK_EX
                fcntl.flock(fd, flag | fcntl.LOCK_NB)
            else:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False

    def _unlock(self, fd):
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_UN)
            else:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass

    def _is_stale(self):
        try:
            age = time.time() - os.stat(self.path).st_mtime
        except OSError:
            return False
        return age > self.lock_timeout

    def acquire(self):
        """Try to acquire the lock, waiting up to ``self.wait`` seconds."""
        deadline = time.time() + self.wait
        while True:
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
            if self._try_lock(fd):
                self._fd = fd
                if not self.shared:
                    try:
                        os.utime(self.path, None)  # record acquisition time
                    except OSError:
                        pass
                return True
            os.close(fd)
            if self._is_stale():
                try:
                    os.remove(self.path)
                except OSError:
                    pass
            if time.time() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self._fd is not None:
            self._unlock(self._fd)
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None

    def __enter__(self):
        if not self.acquire():
            raise LockTimeout(self.message or DEFAULT_BUSY_MESSAGE)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
