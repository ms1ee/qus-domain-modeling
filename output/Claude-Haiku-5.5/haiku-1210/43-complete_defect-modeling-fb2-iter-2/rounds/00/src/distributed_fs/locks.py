"""Cross-process lock files.

A lock is an O_EXCL-created file in temp/locks/. Creation is atomic on Windows,
Linux and macOS. A lock older than the operation timeout, or whose holder
process no longer exists, is treated as stale and removed automatically.
"""

import json
import os
import re
import time
import uuid

from distributed_fs.fsutil import pid_alive, read_json
from distributed_fs.settings import LOCKS_DIR

_SAFE_RE = re.compile(r"[^A-Za-z0-9_.-]")


class LockManager:
    """Acquire and release named resource locks shared between processes."""

    def __init__(self, timeout_seconds=30):
        self.timeout = float(timeout_seconds)
        self._tokens = {}

    def lock_path(self, resource):
        return os.path.join(LOCKS_DIR, _SAFE_RE.sub("_", resource) + ".lock")

    def acquire(self, resource, wait=0.0):
        """Try to acquire ``resource``; wait up to ``wait`` seconds. Returns bool."""
        os.makedirs(LOCKS_DIR, exist_ok=True)
        path = self.lock_path(resource)
        token = uuid.uuid4().hex
        deadline = time.monotonic() + max(0.0, float(wait))
        stale_attempts = 0
        while True:
            try:
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if stale_attempts < 3 and self._is_stale(path):
                    stale_attempts += 1
                    self._remove(path)
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "token": token,
                        "resource": resource,
                        "pid": os.getpid(),
                        "acquired_at": time.time(),
                    },
                    handle,
                )
            self._tokens[resource] = token
            return True

    def release(self, resource):
        """Release a lock previously acquired by this manager."""
        token = self._tokens.pop(resource, None)
        if token is None:
            return
        path = self.lock_path(resource)
        info = read_json(path, None)
        if isinstance(info, dict) and info.get("token") == token:
            self._remove(path)

    def _is_stale(self, path):
        info = read_json(path, None)
        if not isinstance(info, dict):
            try:
                age = time.time() - os.path.getmtime(path)
            except OSError:
                return False
            return age > self.timeout
        try:
            acquired = float(info.get("acquired_at", 0))
        except (TypeError, ValueError):
            return True
        if time.time() - acquired > self.timeout:
            return True
        return not pid_alive(info.get("pid"))

    @staticmethod
    def _remove(path):
        try:
            os.remove(path)
        except OSError:
            pass
