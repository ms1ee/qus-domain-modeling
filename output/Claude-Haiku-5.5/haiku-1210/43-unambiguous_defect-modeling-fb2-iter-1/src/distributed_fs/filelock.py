"""Cross-process lock built on exclusive lock files with timeout-based stale release."""

import json
import os
import re
import time

from distributed_fs import config


class ResourceLock:
    """Lock identified by a resource name. Stale locks older than `timeout` seconds are released."""

    def __init__(self, resource, timeout=30):
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", resource)
        self.path = os.path.join(config.LOCKS_DIR, safe_name + ".lock")
        self.timeout = timeout
        self.held = False

    def _create(self):
        os.makedirs(config.LOCKS_DIR, exist_ok=True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"pid": os.getpid(), "acquired": time.time()}, handle)
        return True

    def _expired(self):
        try:
            return time.time() - os.path.getmtime(self.path) > self.timeout
        except OSError:
            return False

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to `wait` seconds. Returns True on success."""
        deadline = time.time() + wait
        while True:
            if self._create():
                self.held = True
                return True
            if self._expired():
                try:
                    os.remove(self.path)
                except OSError:
                    pass
                continue
            if time.time() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self.held:
            try:
                os.remove(self.path)
            except OSError:
                pass
            self.held = False
