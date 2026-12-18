"""Cross-process file locks based on exclusive lock files (portable across Windows, Linux and macOS).

A lock whose file is older than the operation timeout is considered stale and is broken automatically.
"""

import hashlib
import json
import os
import re
import time

from distributed_fs.config import DEFAULT_OPERATION_TIMEOUT, LOCKS_DIR


def lock_file_path(resource_name):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", resource_name)[:60]
    digest = hashlib.sha1(resource_name.encode("utf-8")).hexdigest()[:12]
    return os.path.join(LOCKS_DIR, f"{safe}.{digest}.lock")


class FileLock:
    def __init__(self, resource_name, owner="0", timeout=DEFAULT_OPERATION_TIMEOUT):
        self.resource_name = resource_name
        self.owner = str(owner)
        self.timeout = timeout
        self.path = lock_file_path(resource_name)
        self.held = False

    def acquire(self, wait=0.0):
        """Try to acquire the lock; wait up to `wait` seconds. Returns True on success."""
        os.makedirs(LOCKS_DIR, exist_ok=True)
        deadline = time.monotonic() + wait
        while True:
            if self._try_create():
                return True
            if self._break_if_stale():
                continue
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)

    def _try_create(self):
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({
                "resource": self.resource_name,
                "owner": self.owner,
                "acquired_time": time.time(),
                "timeout": self.timeout,
            }, handle)
        self.held = True
        return True

    def _break_if_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return True
        if age > self.timeout:
            try:
                os.remove(self.path)
                return True
            except OSError:
                return False
        return False

    def release(self):
        if self.held:
            try:
                os.remove(self.path)
            except OSError:
                pass
            self.held = False
