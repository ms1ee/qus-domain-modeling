"""Inter-process file locking based on exclusive lock files in temp/.

Lock files are created atomically with O_CREAT | O_EXCL, which behaves the same on
Linux, macOS and Windows. A lock whose file is older than the operation timeout is
treated as abandoned and is released automatically.
"""
import json
import os
import time

from distributed_fs.errors import ResourceBusyError
from distributed_fs.paths import TEMP_DIR

POLL_INTERVAL = 0.05


class FileLock:
    """A named inter-process lock stored as temp/<resource>.lock."""

    def __init__(self, resource, timeout=30.0):
        safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in resource)
        self.resource = resource
        self.path = os.path.join(TEMP_DIR, f"{safe[:120]}.lock")
        self.timeout = float(timeout)
        self._held = False

    def _try_create(self):
        os.makedirs(TEMP_DIR, exist_ok=True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"resource": self.resource, "pid": os.getpid(),
                       "acquired_at": time.time()}, handle)
        return True

    def _clear_if_stale(self):
        """Remove the lock file if it outlived the operation timeout.

        Returns True when the lock file no longer exists (so creation may be retried).
        """
        try:
            age = time.time() - os.path.getmtime(self.path)
        except FileNotFoundError:
            return True
        if age < self.timeout:
            return False
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass
        return True

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to `wait` seconds."""
        deadline = time.monotonic() + max(0.0, float(wait))
        while True:
            if self._try_create():
                self._held = True
                return True
            if self._clear_if_stale():
                continue
            if time.monotonic() >= deadline:
                return False
            time.sleep(POLL_INTERVAL)

    def release(self):
        """Release the lock if this object holds it."""
        if self._held:
            try:
                os.remove(self.path)
            except FileNotFoundError:
                pass
            self._held = False

    def __enter__(self):
        if not self.acquire(self.timeout):
            raise ResourceBusyError(
                f"Resource '{self.resource}' is busy, please retry later.")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
