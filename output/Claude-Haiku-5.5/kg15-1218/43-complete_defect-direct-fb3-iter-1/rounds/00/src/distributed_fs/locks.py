"""Inter-process file locks.

A lock is an exclusive lock file created with O_CREAT | O_EXCL inside temp/.
This works the same on Windows, Linux and macOS. A lock older than the
operation timeout is treated as abandoned and is removed automatically.
"""

import json
import os
import re
import time

from distributed_fs import paths

_UNSAFE = re.compile(r"[^A-Za-z0-9_.-]")


class FileLock:
    """Exclusive lock identified by a resource name."""

    def __init__(self, resource, owner="-", stale_after=30.0):
        self.resource = resource
        self.owner = owner
        self.stale_after = float(stale_after)
        self.path = os.path.join(paths.TEMP_DIR, _UNSAFE.sub("_", resource) + ".lock")
        self._held = False

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to ``wait`` seconds."""
        os.makedirs(paths.TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    self._remove()
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            try:
                info = {
                    "resource": self.resource,
                    "owner": self.owner,
                    "pid": os.getpid(),
                    "time": time.time(),
                }
                os.write(fd, json.dumps(info).encode("utf-8"))
            finally:
                os.close(fd)
            self._held = True
            return True

    def is_locked(self):
        """Return True if the lock file exists and is not stale."""
        return os.path.exists(self.path) and not self._is_stale()

    def release(self):
        """Release the lock if this object holds it."""
        if self._held:
            self._remove()
            self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.stale_after

    def _remove(self):
        try:
            os.remove(self.path)
        except OSError:
            pass
