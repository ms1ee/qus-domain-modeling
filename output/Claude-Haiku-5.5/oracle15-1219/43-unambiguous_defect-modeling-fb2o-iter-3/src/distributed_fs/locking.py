"""Cross-process resource locks based on exclusively created lock files.

A lock is held while its lock file exists in temp/. A lock file older than the
operation timeout is treated as abandoned and removed automatically.
"""

import json
import os
import re
import time

from distributed_fs.common import TEMP_DIR, now_iso

POLL_INTERVAL = 0.05


class ResourceLock:
    def __init__(self, resource, owner="-", timeout=30):
        os.makedirs(TEMP_DIR, exist_ok=True)
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", resource)
        self.path = os.path.join(TEMP_DIR, f"lock_{safe_name}.lock")
        self.owner = owner
        self.timeout = timeout
        self.held = False

    def _expired(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _try_create(self):
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"pid": os.getpid(), "owner": self.owner,
                       "acquired_at": now_iso()}, handle)
        self.held = True
        return True

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to `wait` seconds."""
        deadline = time.monotonic() + wait
        while True:
            if self._try_create():
                return True
            if self._expired():
                try:
                    os.remove(self.path)
                except OSError:
                    pass
            if time.monotonic() >= deadline:
                return False
            time.sleep(POLL_INTERVAL)

    def release(self):
        if self.held:
            self.held = False
            try:
                os.remove(self.path)
            except OSError:
                pass
