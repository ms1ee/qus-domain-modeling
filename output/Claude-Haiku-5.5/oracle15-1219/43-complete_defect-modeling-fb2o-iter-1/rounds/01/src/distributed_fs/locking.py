"""Cross-process resource locks built on exclusive lock files.

A lock is held by creating a lock file with O_CREAT | O_EXCL inside temp/locks/.
Lock files older than the operation timeout are treated as abandoned and removed.
"""
import json
import os
import time
from contextlib import contextmanager

from distributed_fs.errors import FSError
from distributed_fs.paths import LOCKS_DIR


class LockBusyError(FSError):
    """Raised when a lock cannot be acquired."""


class ResourceLock:
    def __init__(self, resource, timeout=30, wait=0.0):
        self.resource = resource
        self.timeout = max(1, int(timeout))
        self.wait = float(wait)
        safe_name = "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in resource)
        self.path = os.path.join(LOCKS_DIR, safe_name + ".lock")
        self._held = False

    def acquire(self):
        """Try to acquire the lock, waiting up to self.wait seconds."""
        os.makedirs(LOCKS_DIR, exist_ok=True)
        deadline = time.monotonic() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    self._discard()
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({
                    "resource": self.resource,
                    "pid": os.getpid(),
                    "acquired_at": time.time(),
                    "timeout": self.timeout,
                }, handle)
            self._held = True
            return True

    def release(self):
        if self._held:
            self._discard()
            self._held = False

    def _is_stale(self):
        try:
            modified = os.path.getmtime(self.path)
        except FileNotFoundError:
            return True
        return (time.time() - modified) > self.timeout

    def _discard(self):
        try:
            os.remove(self.path)
        except OSError:
            pass


@contextmanager
def exclusive(resource, timeout, wait=0.0, busy_message=None):
    """Hold an exclusive lock on resource for the duration of the block."""
    lock = ResourceLock(resource, timeout, wait)
    if not lock.acquire():
        raise LockBusyError(busy_message or ("Resource busy: %s" % resource))
    try:
        yield lock
    finally:
        lock.release()
