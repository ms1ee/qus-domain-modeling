"""Lock files created with O_EXCL, with timeout and stale-lock recovery.

Works identically on Windows, Linux and macOS. A lock older than the
operation timeout (30 seconds) is considered abandoned and is released.
"""

import json
import os
import time

from .config import FSError, OP_TIMEOUT


class FileLock:
    def __init__(self, path, stale_after=OP_TIMEOUT, wait=5.0):
        self.path = path
        self.stale_after = stale_after
        self.wait = wait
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

    def try_acquire(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        for attempt in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if attempt == 0 and self._is_stale():
                    self._remove()
                    continue
                return False
            try:
                payload = json.dumps({"pid": os.getpid(), "time": time.time()})
                os.write(fd, payload.encode("utf-8"))
            finally:
                os.close(fd)
            self._held = True
            return True
        return False

    def acquire(self, wait=None):
        limit = self.wait if wait is None else wait
        deadline = time.time() + limit
        while True:
            if self.try_acquire():
                return True
            if time.time() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self._held:
            self._remove()
            self._held = False

    def __enter__(self):
        if not self.acquire():
            raise FSError("Resource is busy. Please retry later.")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
