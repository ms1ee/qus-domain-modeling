"""Cross-platform inter-process file lock based on exclusive lock files.

The lock file is created with O_CREAT | O_EXCL, which is atomic on Windows,
Linux and macOS. A lock older than stale_after seconds is considered
abandoned (operation timeout) and is removed automatically.
"""

import json
import os
import re
import time

from distributed_fs import paths


def _safe_name(resource):
    return re.sub(r"[^A-Za-z0-9._-]", "_", resource)


class FileLock:
    POLL_INTERVAL = 0.05

    def __init__(self, resource, stale_after=30.0):
        os.makedirs(paths.TEMP_DIR, exist_ok=True)
        self.resource = resource
        self.stale_after = float(stale_after)
        self.path = os.path.join(paths.TEMP_DIR, _safe_name(resource) + ".lock")
        self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.stale_after

    def _remove_quietly(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def try_acquire(self):
        """Attempt to take the lock once. Returns True on success."""
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._is_stale():
                    return False
                self._remove_quietly()
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"pid": os.getpid(), "resource": self.resource,
                           "timestamp": time.time()}, handle)
            self._held = True
            return True
        return False

    def acquire(self, wait=0.0):
        """Try to acquire the lock, retrying for up to wait seconds."""
        deadline = time.time() + wait
        while True:
            if self.try_acquire():
                return True
            if time.time() >= deadline:
                return False
            time.sleep(self.POLL_INTERVAL)

    def release(self):
        if self._held:
            self._remove_quietly()
            self._held = False
