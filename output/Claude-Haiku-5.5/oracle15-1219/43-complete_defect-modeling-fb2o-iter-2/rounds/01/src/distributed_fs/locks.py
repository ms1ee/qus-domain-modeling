"""Cross-process lock files stored in temp/locks/ with age-based timeout."""

import json
import os
import re
import time

from distributed_fs import settings


class LockError(Exception):
    """Raised when a lock cannot be obtained."""


class FileLock:
    """Lock identified by a resource name. Stale locks older than timeout are released."""

    def __init__(self, resource, timeout=None, wait=0.0):
        if timeout is None:
            timeout = settings.DEFAULT_SYSTEM["operation_timeout"]
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", resource)
        self.path = os.path.join(settings.LOCKS_DIR, safe + ".lock")
        self.timeout = float(timeout)
        self.wait = float(wait)
        self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def try_acquire(self):
        """Try once to acquire the lock. Returns True on success."""
        os.makedirs(settings.LOCKS_DIR, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._is_stale():
                    return False
                try:
                    os.remove(self.path)
                except OSError:
                    return False
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"pid": os.getpid(), "acquired_at": time.time(),
                           "timeout": self.timeout}, fh)
            self._held = True
            return True
        return False

    def acquire(self, wait=None):
        wait = self.wait if wait is None else wait
        deadline = time.time() + wait
        while True:
            if self.try_acquire():
                return
            if time.time() >= deadline:
                raise LockError(f"Resource busy: {self.path}")
            time.sleep(0.05)

    def release(self):
        if self._held:
            try:
                os.remove(self.path)
            except OSError:
                pass
            self._held = False

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
