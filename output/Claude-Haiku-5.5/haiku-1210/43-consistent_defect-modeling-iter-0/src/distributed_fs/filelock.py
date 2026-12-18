"""Cross-platform lock files with timeout-based stale lock release."""

import json
import os
import time

from distributed_fs.errors import DFSError
from distributed_fs.paths import TEMP_DIR, safe_filename


class FileLock:
    """Exclusive lock implemented with O_CREAT|O_EXCL lock files in temp/.

    A lock whose file is older than `timeout` seconds is considered stale
    and is released automatically.
    """

    def __init__(self, resource_name, timeout=60.0, wait=0.0, lock_dir=TEMP_DIR):
        self.resource_name = resource_name
        self.timeout = float(timeout)
        self.wait = float(wait)
        self.path = os.path.join(lock_dir, safe_filename(resource_name) + ".lock")
        self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return True
        return age > self.timeout

    def _try_create(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"pid": os.getpid(), "resource": self.resource_name,
                       "acquired_at": time.time()}, handle)

    def try_acquire(self):
        if self._held:
            return True
        try:
            self._try_create()
        except FileExistsError:
            if not self._is_stale():
                return False
            try:
                os.remove(self.path)
            except FileNotFoundError:
                pass
            try:
                self._try_create()
            except FileExistsError:
                return False
        self._held = True
        return True

    def acquire(self):
        deadline = time.monotonic() + self.wait
        while True:
            if self.try_acquire():
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self._held:
            try:
                os.remove(self.path)
            except OSError:
                pass
            self._held = False

    def __enter__(self):
        if not self.acquire():
            raise DFSError("Resource is busy. Please retry later.")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


def remove_stale_locks(timeout, lock_dir=TEMP_DIR):
    """Remove lock files older than timeout seconds. Returns the number removed."""
    if not os.path.isdir(lock_dir):
        return 0
    removed = 0
    now = time.time()
    for name in os.listdir(lock_dir):
        if not name.endswith(".lock"):
            continue
        path = os.path.join(lock_dir, name)
        try:
            if now - os.path.getmtime(path) > float(timeout):
                os.remove(path)
                removed += 1
        except OSError:
            pass
    return removed
