"""Inter-process file locks implemented with exclusive lock files.

A lock is created atomically with O_CREAT | O_EXCL inside temp/locks/.
A lock older than the operation timeout is considered abandoned and is
released automatically.
"""
import json
import os
import time

from distributed_fs.errors import DFSError
from distributed_fs.paths import LOCKS_DIR

FILE_BUSY_MESSAGE = "File is being written by another process. Please retry later."
GENERIC_BUSY_MESSAGE = "System resource is busy. Please retry later."


def lock_path(resource):
    """Return the lock file path for a resource name."""
    safe = "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in resource)
    return os.path.join(LOCKS_DIR, safe + ".lock")


def _is_stale(path, timeout):
    try:
        age = time.time() - os.path.getmtime(path)
    except OSError:
        return False
    return age > timeout


def _remove_quietly(path):
    try:
        os.remove(path)
    except OSError:
        pass


def is_locked(resource, timeout=30.0):
    """Return True if a non-stale lock exists for the resource."""
    path = lock_path(resource)
    if not os.path.exists(path):
        return False
    if _is_stale(path, timeout):
        _remove_quietly(path)
        return False
    return True


class ResourceLock:
    """Context manager for an exclusive, cross-process resource lock."""

    def __init__(self, resource, owner="system", timeout=30.0, wait=0.0,
                 busy_message=GENERIC_BUSY_MESSAGE):
        self.resource = resource
        self.owner = owner
        self.timeout = float(timeout)
        self.wait = float(wait)
        self.busy_message = busy_message
        self.path = lock_path(resource)
        self._held = False

    def acquire(self):
        """Try to acquire the lock; wait up to self.wait seconds. Returns bool."""
        os.makedirs(LOCKS_DIR, exist_ok=True)
        deadline = time.time() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if _is_stale(self.path, self.timeout):
                    _remove_quietly(self.path)
                    continue
                if time.time() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({
                    "resource": self.resource,
                    "owner": self.owner,
                    "pid": os.getpid(),
                    "acquired_at": time.time(),
                }, handle)
            self._held = True
            return True

    def release(self):
        if self._held:
            _remove_quietly(self.path)
            self._held = False

    def __enter__(self):
        if not self.acquire():
            raise DFSError(self.busy_message)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
