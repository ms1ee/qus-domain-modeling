"""Inter-process file locks implemented with exclusive lock files in temp/.

A lock is held while its lock file exists. Lock files older than the
operation timeout are considered abandoned and are released automatically.
"""

import json
import os
import time

from distributed_fs.config import TEMP_DIR
from distributed_fs.errors import LockBusyError


class FileLock:
    def __init__(self, name, timeout=30.0, wait=1.0,
                 busy_message="Resource is busy. Please retry later."):
        safe = "".join(c if (c.isalnum() or c in "._-") else "_" for c in name)
        self.path = os.path.join(TEMP_DIR, f"lock_{safe}.lock")
        self.timeout = float(timeout)
        self.wait = float(wait)
        self.busy_message = busy_message
        self._held = False

    def _expired(self):
        try:
            return (time.time() - os.path.getmtime(self.path)) > self.timeout
        except OSError:
            return False

    def _remove(self):
        try:
            os.remove(self.path)
            return True
        except OSError:
            return False

    def acquire(self):
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._expired() and self._remove():
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"pid": os.getpid(), "acquired": time.time()}, fh)
            self._held = True
            return True

    def release(self):
        if self._held:
            self._remove()
            self._held = False

    def __enter__(self):
        if not self.acquire():
            raise LockBusyError(self.busy_message)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
