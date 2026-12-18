"""Cross-process file locks based on exclusive lock files in temp/.

A lock is held while its lock file exists. Lock files older than the
operation timeout are considered abandoned and are removed automatically.
"""
import hashlib
import json
import os
import re
import time

from distributed_fs.paths import TEMP_DIR


class FileLock:
    POLL_INTERVAL = 0.05

    def __init__(self, resource, stale_seconds=30):
        self.resource = resource
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", resource)[:60]
        digest = hashlib.sha256(resource.encode("utf-8")).hexdigest()[:12]
        self.path = os.path.join(TEMP_DIR, f"lock_{safe_name}_{digest}.lock")
        self.stale_seconds = max(1, int(stale_seconds))
        self._held = False

    @property
    def held(self):
        return self._held

    def try_acquire(self):
        """Try once to acquire the lock without waiting."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        self._remove_if_stale()
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(
                {"pid": os.getpid(), "resource": self.resource, "acquired_at": time.time()},
                handle,
            )
        self._held = True
        return True

    def acquire(self, wait_seconds=0.0):
        """Acquire the lock, waiting up to wait_seconds. Returns True on success."""
        deadline = time.monotonic() + max(0.0, wait_seconds)
        while True:
            if self.try_acquire():
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(self.POLL_INTERVAL)

    def release(self):
        """Release the lock if this object holds it."""
        if self._held:
            try:
                os.remove(self.path)
            except OSError:
                pass
            self._held = False

    def _remove_if_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return
        if age > self.stale_seconds:
            try:
                os.remove(self.path)
            except OSError:
                pass
