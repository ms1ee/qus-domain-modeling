"""Cross-platform lock files used for inter-process synchronisation."""

import json
import os
import re
import time

from distributed_fs.config import LOCKS_DIR
from distributed_fs.errors import FSError

_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]")


class LockBusyError(FSError):
    """Raised when a lock cannot be acquired."""

    def __init__(self, message="The resource is busy, please retry later."):
        super().__init__(message)


class ResourceLock:
    """Exclusive lock implemented with O_EXCL lock files.

    A lock whose file is older than the timeout is considered stale and is
    released automatically, so a crashed process cannot block the system.
    """

    def __init__(self, resource, owner, timeout=30.0, wait=0.0):
        self.resource = resource
        self.owner = owner
        self.timeout = float(timeout)
        self.wait = float(wait)
        self.path = os.path.join(LOCKS_DIR, _SAFE_RE.sub("_", resource) + ".lock")
        self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def acquire(self):
        """Try to acquire the lock, waiting up to self.wait seconds."""
        os.makedirs(LOCKS_DIR, exist_ok=True)
        deadline = time.monotonic() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    try:
                        os.remove(self.path)
                        continue
                    except OSError:
                        pass
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({
                    "resource": self.resource,
                    "owner": str(self.owner),
                    "pid": os.getpid(),
                    "acquired_time": time.time(),
                    "timeout_seconds": self.timeout,
                }, handle)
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
            raise LockBusyError()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
