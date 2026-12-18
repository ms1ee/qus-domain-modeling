"""Cross-platform lock files based on O_CREAT | O_EXCL.

A lock is held while its lock file exists. Lock files older than
``stale_after`` seconds are treated as abandoned (operation timeout) and
removed automatically.
"""

import json
import os
import time


class FileLock:
    POLL_INTERVAL = 0.05

    def __init__(self, path, stale_after=30.0):
        self.path = path
        self.stale_after = float(stale_after)
        self._held = False

    @property
    def held(self):
        return self._held

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to ``wait`` seconds."""
        deadline = time.monotonic() + max(0.0, float(wait))
        while True:
            if self._try_create():
                return True
            if self._remove_if_stale():
                continue
            if time.monotonic() >= deadline:
                return False
            time.sleep(self.POLL_INTERVAL)

    def _try_create(self):
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"pid": os.getpid(), "acquired": time.time()}, handle)
        except OSError:
            pass
        self._held = True
        return True

    def _remove_if_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except FileNotFoundError:
            return True
        except OSError:
            return False
        if age <= self.stale_after:
            return False
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass
        except OSError:
            return False
        return True

    def release(self):
        if self._held:
            try:
                os.remove(self.path)
            except OSError:
                pass
            self._held = False
