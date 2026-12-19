"""Inter-process locks based on lock files, and locked JSON updates.

A lock is a file created with O_CREAT|O_EXCL in temp/locks/. A lock whose file
is older than the operation timeout is considered abandoned and is released
automatically.
"""
import json
import os
import time

from distributed_fs.config import operation_timeout
from distributed_fs.errors import FSError
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import LOCKS_DIR

DEFAULT_BUSY = "Resource is busy, please retry later."
SYSTEM_BUSY = "System is busy, please retry later."
LOCK_WAIT_SECONDS = 5.0


class ResourceLock:
    """Cross-process lock identified by a resource name."""

    def __init__(self, resource, stale_after, wait_timeout=0.0, busy_message=DEFAULT_BUSY):
        self.resource = resource
        self.stale_after = float(stale_after)
        self.wait_timeout = float(wait_timeout)
        self.busy_message = busy_message
        safe = "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in resource)
        self.path = os.path.join(LOCKS_DIR, safe + ".lock")
        self._held = False

    def _try_create(self):
        os.makedirs(LOCKS_DIR, exist_ok=True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"pid": os.getpid(), "resource": self.resource,
                       "acquired": time.time()}, fh)
        return True

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.stale_after

    def acquire(self):
        """Try to acquire the lock, waiting up to wait_timeout seconds."""
        deadline = time.monotonic() + self.wait_timeout
        while True:
            if self._try_create():
                self._held = True
                return True
            if self._is_stale():
                try:
                    os.remove(self.path)
                except OSError:
                    pass
                continue
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self._held:
            self._held = False
            try:
                os.remove(self.path)
            except OSError:
                pass

    def __enter__(self):
        if not self.acquire():
            raise FSError(self.busy_message)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


def file_lock(resource, wait_timeout=0.0, busy_message=DEFAULT_BUSY):
    """Create a lock using the configured operation timeout."""
    return ResourceLock(resource, operation_timeout(), wait_timeout, busy_message)


def update_json_locked(resource, path, default, mutator):
    """Read-modify-write a JSON file while holding the named lock.

    mutator(data) may modify data in place; if it raises, nothing is written.
    """
    with file_lock(resource, LOCK_WAIT_SECONDS, SYSTEM_BUSY):
        data = read_json(path, default)
        result = mutator(data)
        write_json(path, data)
        return result
