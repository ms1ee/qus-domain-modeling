"""Cross-platform lock files created exclusively in temp/.

A lock is a file created with O_CREAT|O_EXCL. Locks older than the operation
timeout are considered stale (left by a dead process) and are removed.
"""
import json
import os
import re
import time

from distributed_fs.paths import TEMP_DIR


class FileLock:
    """Named inter-process lock stored as temp/<resource>.lock."""

    def __init__(self, resource, wait=0.0, stale_after=30.0):
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", resource)
        self.path = os.path.join(TEMP_DIR, f"{safe_name}.lock")
        self.wait = float(wait)
        self.stale_after = float(stale_after)
        self.held = False

    def acquire(self):
        """Try to acquire the lock, waiting up to self.wait seconds. Returns bool."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._remove_if_stale():
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"pid": os.getpid(), "acquired": time.time()}, handle)
            self.held = True
            return True

    def _remove_if_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        if age > self.stale_after:
            try:
                os.remove(self.path)
                return True
            except OSError:
                return False
        return False

    def release(self):
        """Release the lock if held by this object."""
        if self.held:
            try:
                os.remove(self.path)
            except OSError:
                pass
            self.held = False
