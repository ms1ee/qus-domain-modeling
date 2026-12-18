"""Cross-process resource locks.

Locks are exclusive lock files created with O_CREAT | O_EXCL inside temp/locks/.
This works identically on Windows, Linux and macOS. A lock older than the
operation timeout is considered abandoned and is released automatically.
"""
import json
import os
import re
import time

from distributed_fs import paths
from distributed_fs.errors import DFSError


class ResourceLock:
    def __init__(self, resource_name, timeout=30, poll_interval=0.05):
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", resource_name)
        self.resource_name = resource_name
        self.path = os.path.join(paths.LOCKS_DIR, safe_name + ".lock")
        self.timeout = timeout
        self.poll_interval = poll_interval
        self._held = False

    def _remove_if_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return True
        if age < self.timeout:
            return False
        try:
            os.remove(self.path)
        except OSError:
            pass
        return True

    def _try_once(self):
        os.makedirs(paths.LOCKS_DIR, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._remove_if_stale():
                    return False
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"pid": os.getpid(), "resource": self.resource_name,
                           "acquired": time.time()}, handle)
            self._held = True
            return True
        return False

    def acquire(self, blocking=True):
        """Acquire the lock. Non-blocking mode returns False when busy."""
        deadline = time.time() + self.timeout
        while True:
            if self._try_once():
                return True
            if not blocking:
                return False
            if time.time() >= deadline:
                raise DFSError("Operation timed out waiting for resource: {}".format(self.resource_name))
            time.sleep(self.poll_interval)

    def release(self):
        if self._held:
            self._held = False
            try:
                os.remove(self.path)
            except OSError:
                pass

    def __enter__(self):
        self.acquire(blocking=True)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
