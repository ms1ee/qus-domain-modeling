"""Named file locks implemented with exclusive lock files.

A lock is created with O_CREAT | O_EXCL, which is atomic on Windows, Linux and
macOS. A lock whose file is older than the operation timeout is considered
abandoned and is removed automatically.
"""

import json
import os
import re
import time

_SAFE = re.compile(r"[^A-Za-z0-9._-]")


def safe_name(name):
    """Make a resource name safe to use inside a file name."""
    return _SAFE.sub("_", str(name))


class LockManager:
    def __init__(self, lock_dir, timeout):
        self.lock_dir = lock_dir
        self.timeout = float(timeout)

    def lock_path(self, name):
        return os.path.join(self.lock_dir, f"lock_{safe_name(name)}.lock")

    def try_acquire(self, name, owner, wait=0.0):
        """Acquire the lock; wait up to `wait` seconds. Returns True on success."""
        path = self.lock_path(name)
        deadline = time.monotonic() + max(0.0, float(wait))
        os.makedirs(self.lock_dir, exist_ok=True)
        while True:
            try:
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._expired(path) and self._remove(path):
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"owner": str(owner), "pid": os.getpid(), "acquired": time.time()}, handle)
            return True

    def release(self, name):
        self._remove(self.lock_path(name))

    def is_locked(self, name):
        path = self.lock_path(name)
        return os.path.exists(path) and not self._expired(path)

    def _expired(self, path):
        try:
            age = time.time() - os.path.getmtime(path)
        except OSError:
            return False
        return age > self.timeout

    @staticmethod
    def _remove(path):
        try:
            os.remove(path)
            return True
        except OSError:
            return False
