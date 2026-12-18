"""Cross-process file locking based on atomic lock-file creation.

Lock files live in temp/. A lock older than LOCK_TIMEOUT_SECONDS is
considered stale (operation timeout) and is released automatically.
"""
import json
import os
import re
import time

from distributed_fs.paths import LOCK_TIMEOUT_SECONDS, TEMP_DIR


class LockBusyError(RuntimeError):
    """Raised when a lock cannot be acquired within the wait period."""


def _safe_name(resource):
    return re.sub(r"[^A-Za-z0-9._-]", "_", resource)


class FileLock:
    """Exclusive lock identified by a resource name; usable as a context manager."""

    def __init__(self, resource, wait=1.0, busy_message=None, poll_interval=0.05):
        self.resource = resource
        self.wait = float(wait)
        self.busy_message = busy_message or f"Resource '{resource}' is busy, please retry later."
        self.poll_interval = poll_interval
        self.path = os.path.join(TEMP_DIR, _safe_name(resource) + ".lock")
        self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > LOCK_TIMEOUT_SECONDS

    def _remove_stale(self):
        try:
            os.remove(self.path)
            return True
        except OSError:
            return False

    def acquire(self):
        """Try to acquire the lock, waiting up to self.wait seconds."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale() and self._remove_stale():
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(self.poll_interval)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"resource": self.resource, "pid": os.getpid(),
                           "acquired_at": time.time()}, handle)
            self._held = True
            return True

    def release(self):
        """Release the lock if held by this object."""
        if self._held:
            try:
                os.remove(self.path)
            except OSError:
                pass
            self._held = False

    def __enter__(self):
        if not self.acquire():
            raise LockBusyError(self.busy_message)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
