"""Cross-process file locks based on exclusive lock files with timeout."""
import hashlib
import json
import os
import re
import time

from distributed_fs.errors import FSError
from distributed_fs.paths import TEMP_DIR

LOCK_TIMEOUT_SECONDS = 60


def lock_path_for(resource_name):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", resource_name)[:80]
    digest = hashlib.sha1(resource_name.encode("utf-8")).hexdigest()[:12]
    return os.path.join(TEMP_DIR, f"{safe}_{digest}.lock")


class FileLock:
    """Exclusive lock identified by resource name.

    Lock files older than `timeout` seconds are considered abandoned and removed.
    """

    def __init__(self, resource_name, wait=10.0, busy_message=None, timeout=LOCK_TIMEOUT_SECONDS):
        self.resource_name = resource_name
        self.wait = wait
        self.timeout = timeout
        self.busy_message = busy_message
        self.path = lock_path_for(resource_name)
        self._held = False

    def try_acquire(self):
        os.makedirs(TEMP_DIR, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            except FileExistsError:
                if not self._break_if_stale():
                    return False
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"pid": os.getpid(), "resource": self.resource_name,
                           "acquired_at": time.time()}, handle)
            self._held = True
            return True
        return False

    def _break_if_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except FileNotFoundError:
            return True
        if age < self.timeout:
            return False
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass
        return True

    def acquire(self):
        deadline = time.monotonic() + max(0.0, self.wait)
        while True:
            if self.try_acquire():
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self._held:
            self._held = False
            try:
                os.remove(self.path)
            except FileNotFoundError:
                pass

    def __enter__(self):
        if not self.acquire():
            raise FSError(self.busy_message or
                          f"Resource '{self.resource_name}' is busy. Please retry later.")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
