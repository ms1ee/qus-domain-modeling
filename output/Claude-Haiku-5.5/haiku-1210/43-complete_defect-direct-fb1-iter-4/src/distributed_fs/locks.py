"""File-based locks (lock files created with O_EXCL) stored in temp/."""

import json
import os
import time

from distributed_fs.paths import TEMP_DIR


class FileLock:
    """Inter-process lock identified by a resource name.

    A lock older than ``stale_after`` seconds is considered abandoned
    (operation timeout) and is removed automatically.
    """

    def __init__(self, name, stale_after=30.0):
        self.name = name
        self.path = os.path.join(TEMP_DIR, f"lock_{name}.lock")
        self.stale_after = float(stale_after)
        self._held = False

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to ``wait`` seconds."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + max(0.0, float(wait))
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    self._break_stale()
                    if self._exists() and time.monotonic() >= deadline:
                        return False
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            try:
                payload = {"pid": os.getpid(), "resource": self.name, "acquired": time.time()}
                os.write(fd, json.dumps(payload).encode("utf-8"))
            finally:
                os.close(fd)
            self._held = True
            return True

    def _exists(self):
        return os.path.exists(self.path)

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.stale_after

    def _break_stale(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def release(self):
        if self._held:
            self._held = False
            try:
                os.remove(self.path)
            except OSError:
                pass

    def __enter__(self):
        if not self.acquire():
            raise RuntimeError(f"Lock busy: {self.name}")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
