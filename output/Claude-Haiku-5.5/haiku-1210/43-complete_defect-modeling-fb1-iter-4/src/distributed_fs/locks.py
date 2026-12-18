"""File-based locks (cross-process) implemented with O_CREAT | O_EXCL lock files in temp/."""
import json
import os
import time
from contextlib import contextmanager

from distributed_fs import paths
from distributed_fs.errors import FSError


class FileLock:
    """Lock file located in temp/. Locks older than the timeout are considered stale."""

    def __init__(self, resource_name, timeout_seconds=30):
        safe_name = "".join(ch if (ch.isalnum() or ch in "._-") else "_" for ch in resource_name)
        self.path = os.path.join(paths.TEMP_DIR, safe_name + ".lock")
        self.timeout_seconds = timeout_seconds
        self.held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout_seconds

    def _remove(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def acquire(self, wait_seconds=0.0):
        """Try to acquire the lock, waiting up to ``wait_seconds``. Returns True on success."""
        os.makedirs(paths.TEMP_DIR, exist_ok=True)
        deadline = time.time() + wait_seconds
        stale_checked = False
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not stale_checked and self._is_stale():
                    stale_checked = True
                    self._remove()
                    continue
                if time.time() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"pid": os.getpid(), "acquired_at": time.time(),
                           "timeout_seconds": self.timeout_seconds}, handle)
            self.held = True
            return True

    def release(self):
        if self.held:
            self._remove()
            self.held = False


@contextmanager
def resource_lock(resource_name, wait_seconds=0.0, timeout_seconds=30,
                  busy_message="Resource is busy. Please retry later."):
    """Context manager acquiring a named cross-process lock or raising FSError."""
    lock = FileLock(resource_name, timeout_seconds)
    if not lock.acquire(wait_seconds):
        raise FSError(busy_message)
    try:
        yield lock
    finally:
        lock.release()
