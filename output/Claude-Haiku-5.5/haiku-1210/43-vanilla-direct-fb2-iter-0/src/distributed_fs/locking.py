"""Lock-file based inter-process locking with stale-lock timeout."""
import os
import re
import time

from distributed_fs.config import TEMP_DIR
from distributed_fs.errors import FSError

BUSY_MESSAGE = "File is being written by another process. Please retry later."


def safe_name(name):
    """Convert an arbitrary resource name into a safe file name fragment."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", name)


class LockBusyError(FSError):
    """Raised when a lock cannot be acquired."""


class FileLock:
    """A cross-platform lock implemented with exclusive lock files in temp/.

    A lock file older than `timeout` seconds is considered abandoned
    (operation timeout) and is removed automatically.
    """

    POLL_INTERVAL = 0.05

    def __init__(self, resource, timeout=30.0, wait=0.0):
        self.resource = resource
        self.timeout = float(timeout)
        self.wait = float(wait)
        self.path = os.path.join(TEMP_DIR, f"lock_{safe_name(resource)}.lock")
        self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def acquire(self):
        """Try to acquire the lock, waiting up to `wait` seconds."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.time() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    try:
                        os.remove(self.path)
                        continue
                    except FileNotFoundError:
                        continue
                    except OSError:
                        pass
                if time.time() >= deadline:
                    return False
                time.sleep(self.POLL_INTERVAL)
                continue
            try:
                os.write(fd, f"{os.getpid()} {time.time()}".encode("ascii"))
            finally:
                os.close(fd)
            self._held = True
            return True

    def release(self):
        if self._held:
            self._held = False
            try:
                os.remove(self.path)
            except OSError:
                pass

    def __enter__(self):
        if not self.acquire():
            raise LockBusyError(
                f"Resource '{self.resource}' is locked by another process. Please retry later."
            )
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
