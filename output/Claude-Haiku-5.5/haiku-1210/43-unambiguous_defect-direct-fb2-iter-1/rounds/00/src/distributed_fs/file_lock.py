"""Inter-process lock built on exclusively created lock files.

A lock file older than the operation timeout is treated as abandoned and removed,
so a crashed process cannot hold a resource forever. This works identically on
Windows, Linux and macOS using only the standard library.
"""
import json
import os
import re
import time

from distributed_fs.paths import LOCK_DIR


class FileLock:
    def __init__(self, resource, timeout=30.0):
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", resource)
        self.path = os.path.join(LOCK_DIR, safe_name + ".lock")
        self.timeout = float(timeout)
        self._held = False

    def _try_create(self):
        os.makedirs(LOCK_DIR, exist_ok=True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"pid": os.getpid(), "time": time.time()}, f)
        self._held = True
        return True

    def _expired(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def acquire(self, wait=0.0):
        """Try to take the lock, waiting up to `wait` seconds. Returns True on success."""
        deadline = time.monotonic() + max(0.0, float(wait))
        while True:
            if self._try_create():
                return True
            if self._expired():
                try:
                    os.remove(self.path)
                except OSError:
                    pass
                if self._try_create():
                    return True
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
