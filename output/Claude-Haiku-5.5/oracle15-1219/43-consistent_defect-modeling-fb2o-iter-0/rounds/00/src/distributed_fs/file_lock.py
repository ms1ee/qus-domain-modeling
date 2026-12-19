"""Inter-process file locks implemented with fcntl (POSIX) or msvcrt (Windows)."""
import contextlib
import json
import os
import time

from distributed_fs import paths
from distributed_fs.errors import LockBusyError

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None

OPERATION_TIMEOUT = 60.0


class FileLock:
    """A lock identified by a resource name; the lock file lives in temp/.

    The holder writes its pid and acquisition time into the lock file. A lock
    held longer than the operation timeout is considered stale and is released
    automatically by removing the lock file.
    """

    def __init__(self, resource, timeout=OPERATION_TIMEOUT):
        os.makedirs(paths.TEMP_DIR, exist_ok=True)
        self.resource = resource
        self.timeout = float(timeout)
        self.path = os.path.join(paths.TEMP_DIR, f"{resource}.lock")
        self._fd = None

    @staticmethod
    def _try_lock(fd, shared):
        if fcntl is not None:
            mode = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
            fcntl.flock(fd, mode | fcntl.LOCK_NB)
        else:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)

    @staticmethod
    def _unlock(fd):
        if fcntl is not None:
            fcntl.flock(fd, fcntl.LOCK_UN)
        else:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

    def _read_holder(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                return json.load(handle)
        except (OSError, ValueError):
            return None

    def _is_stale(self):
        info = self._read_holder()
        if not isinstance(info, dict) or "acquired" not in info:
            return False
        try:
            return time.time() - float(info["acquired"]) > self.timeout
        except (TypeError, ValueError):
            return False

    def try_acquire(self, shared=False):
        """Try once to take the lock without blocking. Returns True on success."""
        for attempt in range(2):
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
            try:
                self._try_lock(fd, shared)
            except OSError:
                os.close(fd)
                if attempt == 0 and self._is_stale():
                    try:
                        os.remove(self.path)
                    except OSError:
                        return False
                    continue
                return False
            self._fd = fd
            payload = json.dumps({"pid": os.getpid(), "acquired": time.time()}).encode("utf-8")
            os.ftruncate(fd, 0)
            os.lseek(fd, 0, os.SEEK_SET)
            os.write(fd, payload)
            return True
        return False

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


@contextlib.contextmanager
def file_lock(resource, shared=False, wait=0.0, timeout=OPERATION_TIMEOUT):
    """Context manager acquiring a lock on resource.

    Waits up to `wait` seconds; raises LockBusyError if it cannot be acquired.
    """
    lock = FileLock(resource, timeout)
    deadline = time.monotonic() + max(0.0, float(wait))
    while not lock.try_acquire(shared):
        if time.monotonic() >= deadline:
            if resource.startswith("file_"):
                raise LockBusyError("File is being written by another process. Please retry later.")
            raise LockBusyError("Resource is busy (in use by another process). Please retry later.")
        time.sleep(0.05)
    try:
        yield lock
    finally:
        lock.release()
