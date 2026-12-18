"""Cross-process file locks based on exclusive lock files with stale-lock recovery.

A lock is held while its lock file exists. A lock file older than the
operation timeout is considered abandoned and is removed automatically.
"""

import hashlib
import json
import os
import time

from distributed_fs import paths


class LockTimeout(Exception):
    """Raised when a lock cannot be acquired in time."""


class FileLock:
    POLL_INTERVAL = 0.05

    def __init__(self, resource, stale_after=30.0, wait=0.0):
        self.resource = resource
        self.stale_after = float(stale_after)
        self.wait = float(wait)
        digest = hashlib.sha1(resource.encode("utf-8")).hexdigest()
        self.path = os.path.join(paths.LOCKS_DIR, digest + ".lock")
        self._held = False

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

    def acquire(self):
        """Try to acquire the lock, waiting up to self.wait seconds."""
        os.makedirs(paths.LOCKS_DIR, exist_ok=True)
        deadline = time.time() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale() and self._break_stale():
                    continue
                if time.time() >= deadline:
                    return False
                time.sleep(self.POLL_INTERVAL)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"pid": os.getpid(), "resource": self.resource,
                           "time": time.time()}, handle)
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
            raise LockTimeout(f"Timed out waiting for lock: {self.resource}")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
