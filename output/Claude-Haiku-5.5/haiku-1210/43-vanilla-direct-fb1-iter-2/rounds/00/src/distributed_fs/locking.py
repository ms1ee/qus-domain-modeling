"""Cross-process file lock based on exclusive lock files in temp/.

A lock is held while its lock file exists. Lock files older than the timeout
are considered abandoned and are removed automatically.
"""

import json
import os
import re
import time
import uuid

from distributed_fs.paths import TEMP_DIR

LOCK_TIMEOUT = 30.0


def _lock_file_path(resource):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", resource)
    return os.path.join(TEMP_DIR, f"lock_{safe}.lock")


class FileLock:
    """Non-reentrant inter-process lock identified by a resource name."""

    def __init__(self, resource, owner="", timeout=LOCK_TIMEOUT):
        self.resource = resource
        self.owner = owner
        self.timeout = float(timeout)
        self.path = _lock_file_path(resource)
        self.token = None

    def _is_expired(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _remove_quietly(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def try_acquire(self):
        """Try once to take the lock. Returns True on success."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        for _ in range(3):
            token = uuid.uuid4().hex
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not os.path.exists(self.path) or self._is_expired():
                    self._remove_quietly()
                    continue
                return False
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(
                    {
                        "token": token,
                        "owner": self.owner,
                        "pid": os.getpid(),
                        "timestamp": time.time(),
                    },
                    fh,
                )
            self.token = token
            return True
        return False

    def acquire(self, wait_timeout=0.0):
        """Acquire the lock, retrying for up to wait_timeout seconds."""
        deadline = time.time() + float(wait_timeout)
        while True:
            if self.try_acquire():
                return True
            if time.time() >= deadline:
                return False
            time.sleep(0.02)

    def release(self):
        """Release the lock if this instance still owns it."""
        if self.token is None:
            return
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if data.get("token") == self.token:
                os.remove(self.path)
        except (OSError, ValueError):
            pass
        self.token = None
