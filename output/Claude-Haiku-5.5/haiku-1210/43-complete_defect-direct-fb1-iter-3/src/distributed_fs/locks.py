"""Cross-platform file-based locks using exclusive lock files in temp/.

A lock file older than the operation timeout is considered abandoned and is
automatically removed.
"""
import hashlib
import os
import time

from .config import TEMP_DIR, FSError


class LockBusy(FSError):
    """Raised when a lock cannot be acquired within the timeout."""


class FileLock:
    POLL_INTERVAL = 0.05

    def __init__(self, resource, timeout=30.0, lock_dir=None):
        self.resource = resource
        self.timeout = float(timeout)
        self.lock_dir = lock_dir or TEMP_DIR
        digest = hashlib.sha1(resource.encode("utf-8")).hexdigest()
        self.path = os.path.join(self.lock_dir, f"{digest}.lock")
        self._held = False

    def acquire(self, wait=True):
        os.makedirs(self.lock_dir, exist_ok=True)
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._expired():
                    self._remove()
                    continue
                if not wait or time.monotonic() >= deadline:
                    return False
                time.sleep(self.POLL_INTERVAL)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(f"{os.getpid()} {self.resource} {time.time()}")
            self._held = True
            return True

    def _expired(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _remove(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def release(self):
        if self._held:
            self._held = False
            self._remove()

    def __enter__(self):
        if not self.acquire(wait=True):
            raise LockBusy(f"Resource is busy: {self.resource}")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
