"""Cross-platform lock files built on O_CREAT | O_EXCL.

A lock file older than the operation timeout is considered abandoned and is
removed automatically.
"""

import os
import time
from contextlib import contextmanager

from distributed_fs.config import TEMP_DIR
from distributed_fs.errors import FSError

DEFAULT_STALE_AFTER = 60.0
POLL_INTERVAL = 0.05


class FileLock:
    """A named lock stored as temp/<name>.lock."""

    def __init__(self, name, stale_after=DEFAULT_STALE_AFTER):
        self.path = os.path.join(TEMP_DIR, f"{name}.lock")
        self.stale_after = float(stale_after)
        self.held = False

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to `wait` seconds. Returns bool."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + max(0.0, wait)
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._expired() and self._remove_stale():
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(POLL_INTERVAL)
                continue
            with os.fdopen(fd, "w") as f:
                f.write(f"{os.getpid()} {time.time()}")
            self.held = True
            return True

    def release(self):
        if self.held:
            try:
                os.remove(self.path)
            except OSError:
                pass
            self.held = False

    def _expired(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.stale_after

    def _remove_stale(self):
        try:
            os.remove(self.path)
            return True
        except OSError:
            return False


@contextmanager
def file_lock(name, wait=0.0, busy_message=None, stale_after=None):
    """Context manager that holds the named lock or raises FSError."""
    lock = FileLock(name, stale_after if stale_after else DEFAULT_STALE_AFTER)
    if not lock.acquire(wait):
        raise FSError(busy_message or f"Resource '{name}' is busy. Please retry later.")
    try:
        yield lock
    finally:
        lock.release()
