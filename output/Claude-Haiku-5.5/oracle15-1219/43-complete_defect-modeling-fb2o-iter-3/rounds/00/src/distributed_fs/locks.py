"""Cross-process file locks based on exclusive lock files stored in temp/."""

import json
import os
import re
import time
import uuid

from distributed_fs.config import TEMP_DIR


def lock_path(resource):
    """Return the lock file path for a resource name."""
    safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", resource)
    return os.path.join(TEMP_DIR, f"{safe_name}.lock")


class FileLock:
    """Exclusive lock identified by a resource name.

    Locks older than ``timeout`` seconds are considered stale and are
    automatically broken so that crashed processes cannot block the system.
    """

    POLL_INTERVAL = 0.05

    def __init__(self, resource, owner, timeout=30):
        self.resource = resource
        self.owner = owner
        self.timeout = float(timeout)
        self.path = lock_path(resource)
        self.token = uuid.uuid4().hex
        self.held = False

    def acquire(self, wait_seconds=0.0):
        """Try to acquire the lock, waiting up to ``wait_seconds``."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.time() + max(0.0, float(wait_seconds))
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale() and self._remove_file():
                    continue
                if time.time() >= deadline:
                    return False
                time.sleep(self.POLL_INTERVAL)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "resource": self.resource,
                        "owner": self.owner,
                        "token": self.token,
                        "acquired_time": time.time(),
                        "timeout": self.timeout,
                    },
                    handle,
                )
            self.held = True
            return True

    def release(self):
        """Release the lock if this object holds it."""
        if not self.held:
            return
        self.held = False
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                info = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(info, dict) and info.get("token") == self.token:
            self._remove_file()

    def _is_stale(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                info = json.load(handle)
            acquired = float(info["acquired_time"])
            timeout = float(info.get("timeout", self.timeout))
        except (OSError, ValueError, KeyError, TypeError):
            try:
                acquired = os.path.getmtime(self.path)
            except OSError:
                return False
            timeout = self.timeout
        return time.time() - acquired > timeout

    def _remove_file(self):
        try:
            os.remove(self.path)
            return True
        except FileNotFoundError:
            return True
        except OSError:
            return False
