"""Cross-platform lock files (exclusive creation) with stale-lock expiry."""
import json
import os
import re
import time

from distributed_fs.errors import FSError
from distributed_fs.paths import TEMP_DIR


class FileLock:
    """A named inter-process lock stored as a lock file in temp/.

    A lock older than ``stale_after`` seconds (the operation timeout) is
    considered abandoned and is automatically released.
    """

    def __init__(self, name, stale_after=30.0, wait=10.0):
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", name)
        os.makedirs(TEMP_DIR, exist_ok=True)
        self.path = os.path.join(TEMP_DIR, f"{safe}.lock")
        self.stale_after = float(stale_after)
        self.wait = float(wait)
        self.held = False

    def _try_create(self):
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps({"pid": os.getpid(), "time": time.time()}))
        return True

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.stale_after

    def acquire(self, wait=None):
        """Try to acquire the lock, waiting up to ``wait`` seconds."""
        if wait is None:
            wait = self.wait
        deadline = time.monotonic() + max(0.0, float(wait))
        while True:
            if self._try_create():
                self.held = True
                return True
            if self._is_stale():
                try:
                    os.remove(self.path)
                    continue
                except OSError:
                    pass
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self.held:
            self.held = False
            try:
                os.remove(self.path)
            except OSError:
                pass

    def __enter__(self):
        if not self.acquire():
            raise FSError("Resource is busy. Please retry later.")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
