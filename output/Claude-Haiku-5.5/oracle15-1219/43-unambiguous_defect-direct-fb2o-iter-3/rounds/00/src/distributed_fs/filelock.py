"""Inter-process lock based on exclusive lock-file creation.

Works identically on Windows, Linux and macOS using only the standard library.
A lock whose file is older than the operation timeout is considered stale and
is released automatically.
"""

import json
import os
import time

from distributed_fs.settings import LOCKS_DIR


class FileLock:
    def __init__(self, resource, stale_after=30.0):
        safe_name = "".join(c if (c.isalnum() or c in "-_.") else "_" for c in resource)
        self.resource = resource
        self.path = os.path.join(LOCKS_DIR, safe_name + ".lock")
        self.stale_after = float(stale_after)
        self._held = False

    def _try_create(self):
        os.makedirs(LOCKS_DIR, exist_ok=True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({
                "pid": os.getpid(),
                "resource": self.resource,
                "acquired": time.time(),
            }))
        return True

    def _remove_if_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        if age <= self.stale_after:
            return False
        try:
            os.remove(self.path)
        except OSError:
            return False
        return True

    def try_acquire(self):
        """Attempt to acquire the lock once without waiting."""
        if self._try_create():
            self._held = True
            return True
        if self._remove_if_stale() and self._try_create():
            self._held = True
            return True
        return False

    def acquire(self, wait=0.0):
        """Acquire the lock, retrying for up to `wait` seconds."""
        deadline = time.time() + wait
        while True:
            if self.try_acquire():
                return True
            if time.time() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self._held:
            self._held = False
            try:
                os.remove(self.path)
            except OSError:
                pass
