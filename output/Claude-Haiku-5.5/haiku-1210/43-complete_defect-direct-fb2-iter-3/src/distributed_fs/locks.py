"""Inter-process file locks implemented with exclusive lock files in temp/.

A lock is acquired by atomically creating ``temp/<resource>.lock`` with O_EXCL.
Locks older than the operation timeout are considered stale and are removed,
so a crashed process cannot block the system forever.
"""

import json
import os
import time

from distributed_fs import settings


def lock_path(resource):
    safe = "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in str(resource))
    return os.path.join(settings.TEMP_DIR, f"{safe}.lock")


class FileLock:
    def __init__(self, resource, timeout=settings.OPERATION_TIMEOUT):
        self.resource = str(resource)
        self.path = lock_path(self.resource)
        self.timeout = float(timeout)
        self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return True
        return age > self.timeout

    def _remove_quietly(self):
        try:
            os.remove(self.path)
            return True
        except FileNotFoundError:
            return True
        except OSError:
            return False

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to ``wait`` seconds. Returns True on success."""
        os.makedirs(settings.TEMP_DIR, exist_ok=True)
        deadline = time.time() + max(0.0, float(wait))
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale() and self._remove_quietly():
                    continue
                if time.time() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(
                    {"pid": os.getpid(), "resource": self.resource, "acquired": time.time()},
                    handle,
                )
            self._held = True
            return True

    def release(self):
        if self._held:
            self._remove_quietly()
            self._held = False
