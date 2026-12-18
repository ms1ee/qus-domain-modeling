"""Cross-platform lock files used for inter-process synchronization.

A lock is an exclusively created file in temp/locks/. A lock whose file is older
than the operation timeout is considered abandoned and is removed automatically.
"""
import json
import os
import time

from distributed_fs.paths import LOCKS_DIR


class FileLock:
    """Exclusive lock identified by a resource name."""

    MAX_STALE_REMOVALS = 5

    def __init__(self, resource, owner, timeout=30, wait=0.0):
        self.resource = str(resource)
        self.owner = str(owner)
        self.timeout = float(timeout)
        self.wait = float(wait)
        self.path = os.path.join(LOCKS_DIR, f"{self.resource}.lock")
        self.held = False

    def _try_create(self):
        os.makedirs(LOCKS_DIR, exist_ok=True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({
                "resource": self.resource,
                "owner": self.owner,
                "pid": os.getpid(),
                "acquired": time.time(),
                "timeout": self.timeout,
            }, handle)
        return True

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return True
        return age > self.timeout

    def acquire(self):
        """Try to acquire the lock, waiting up to self.wait seconds. Returns True on success."""
        deadline = time.time() + self.wait
        stale_removals = 0
        while True:
            if self._try_create():
                self.held = True
                return True
            if self._is_stale() and stale_removals < self.MAX_STALE_REMOVALS:
                stale_removals += 1
                try:
                    os.remove(self.path)
                except OSError:
                    pass
                continue
            if time.time() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        """Release the lock if this object holds it."""
        if self.held:
            try:
                os.remove(self.path)
            except OSError:
                pass
            self.held = False
