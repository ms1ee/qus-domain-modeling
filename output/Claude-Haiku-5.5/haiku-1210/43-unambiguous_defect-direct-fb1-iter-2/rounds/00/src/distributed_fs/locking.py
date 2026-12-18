"""Cross-process locks based on exclusively created lock files in temp/.

A lock file that is older than the operation timeout is considered abandoned
and is released automatically.
"""
import json
import os
import re
import time
from contextlib import contextmanager

from distributed_fs.errors import FSError
from distributed_fs.paths import TEMP_DIR

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]")


class FileLock:
    """Exclusive lock identified by a resource name."""

    def __init__(self, resource, owner, timeout):
        self.resource = resource
        self.owner = owner
        self.timeout = float(timeout)
        self.path = os.path.join(TEMP_DIR, "lock_" + _UNSAFE.sub("_", resource) + ".lock")
        self._held = False

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to ``wait`` seconds. Returns bool."""
        deadline = time.monotonic() + max(0.0, float(wait))
        while True:
            if self._try_create():
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)

    def _try_create(self):
        os.makedirs(TEMP_DIR, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._expired():
                    return False
                self._remove()
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "resource": self.resource,
                        "owner": self.owner,
                        "pid": os.getpid(),
                        "time": time.time(),
                    },
                    handle,
                )
            self._held = True
            return True
        return False

    def _expired(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except FileNotFoundError:
            return True
        return age > self.timeout

    def _remove(self):
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass

    def release(self):
        if self._held:
            self._remove()
            self._held = False


@contextmanager
def state_lock(name, owner, timeout, wait=5.0):
    """Hold a short-lived lock protecting a shared state file."""
    lock = FileLock(name, owner, timeout)
    if not lock.acquire(wait=wait):
        raise FSError("System is busy, please retry later.")
    try:
        yield lock
    finally:
        lock.release()
