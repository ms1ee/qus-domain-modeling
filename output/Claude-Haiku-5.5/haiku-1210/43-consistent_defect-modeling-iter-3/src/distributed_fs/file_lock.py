"""Cross-platform lock files built on O_CREAT | O_EXCL.

A lock whose file is older than the stale threshold is considered abandoned
(for example, the owning process crashed or exceeded the operation timeout)
and is removed automatically.
"""

import json
import os
import time


class LockBusyError(Exception):
    """Raised when a lock cannot be acquired within the allowed wait time."""


class FileLock:
    """Inter-process lock identified by a lock file path."""

    def __init__(self, lock_path, stale_seconds=30.0, wait_seconds=0.0, owner=None):
        self.lock_path = lock_path
        self.stale_seconds = float(stale_seconds)
        self.wait_seconds = float(wait_seconds)
        self.owner = owner or f"pid-{os.getpid()}"
        self._held = False

    @property
    def held(self):
        return self._held

    def acquire(self):
        """Try to acquire the lock. Returns True on success, False otherwise."""
        os.makedirs(os.path.dirname(os.path.abspath(self.lock_path)), exist_ok=True)
        deadline = time.monotonic() + self.wait_seconds
        while True:
            try:
                fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale() and self._remove_quietly():
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            try:
                payload = {"owner": self.owner, "pid": os.getpid(), "acquired_at": time.time()}
                os.write(fd, json.dumps(payload).encode("utf-8"))
            finally:
                os.close(fd)
            self._held = True
            return True

    def release(self):
        """Release the lock if this object holds it."""
        if self._held:
            self._remove_quietly()
            self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.lock_path)
        except OSError:
            return False
        return age > self.stale_seconds

    def _remove_quietly(self):
        try:
            os.remove(self.lock_path)
            return True
        except FileNotFoundError:
            return True
        except OSError:
            return False

    def __enter__(self):
        if not self.acquire():
            raise LockBusyError(self.lock_path)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
