"""Cross-process lock files implemented with exclusive file creation.

Lock files live in temp/. A lock older than the operation timeout is treated
as abandoned and is automatically released.
"""
import json
import os
import re
import time
from contextlib import contextmanager

from distributed_fs import paths

POLL_INTERVAL = 0.05


class LockManager:
    def __init__(self, timeout=60, lock_dir=None):
        self.timeout = float(timeout)
        self.lock_dir = lock_dir or paths.TEMP_DIR

    def _path(self, name):
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", name)
        return os.path.join(self.lock_dir, f"{safe}.lock")

    def _try_create(self, path):
        os.makedirs(self.lock_dir, exist_ok=True)
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"pid": os.getpid(), "acquired_at": time.time()}))
        return True

    def _is_stale(self, path):
        try:
            age = time.time() - os.path.getmtime(path)
        except OSError:
            return False
        return age > self.timeout

    @staticmethod
    def _remove_quietly(path):
        try:
            os.remove(path)
        except OSError:
            pass

    def try_acquire(self, name, wait=0.0):
        """Try to acquire the named lock, waiting up to `wait` seconds."""
        path = self._path(name)
        deadline = time.monotonic() + max(0.0, wait)
        while True:
            if self._try_create(path):
                return True
            if self._is_stale(path):
                self._remove_quietly(path)
                if self._try_create(path):
                    return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(POLL_INTERVAL)

    def release(self, name):
        self._remove_quietly(self._path(name))

    @contextmanager
    def hold(self, name, wait=0.0):
        """Context manager yielding True if the lock was acquired."""
        acquired = self.try_acquire(name, wait)
        try:
            yield acquired
        finally:
            if acquired:
                self.release(name)
