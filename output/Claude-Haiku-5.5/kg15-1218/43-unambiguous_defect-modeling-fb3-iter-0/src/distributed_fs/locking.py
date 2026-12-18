"""Cross-platform resource locks implemented with exclusive lock files in temp/.

A lock is created with O_CREAT | O_EXCL, which is atomic on every supported
platform. Locks older than the operation timeout are considered abandoned and
are released automatically.
"""
import json
import os
import re
import time
import uuid

from distributed_fs import paths

POLL_INTERVAL = 0.05


def lock_file_path(resource):
    """Path of the lock file identified by a resource name."""
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", resource)
    return os.path.join(paths.TEMP_DIR, f"lock_{safe}.lock")


class FileLock:
    """Exclusive inter-process lock identified by a resource name."""

    def __init__(self, resource, owner, timeout=30.0):
        self.resource = resource
        self.owner = str(owner)
        self.timeout = float(timeout)
        self.path = lock_file_path(resource)
        self.token = uuid.uuid4().hex
        self._held = False

    def _create(self):
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "resource": self.resource,
                    "owner": self.owner,
                    "pid": os.getpid(),
                    "token": self.token,
                    "acquired_at": time.time(),
                },
                handle,
            )
        return True

    def _is_expired(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _try_acquire(self):
        os.makedirs(paths.TEMP_DIR, exist_ok=True)
        if self._create():
            return True
        if self._is_expired():
            try:
                os.remove(self.path)
            except OSError:
                return False
            return self._create()
        return False

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to `wait` seconds. Returns True on success."""
        deadline = time.monotonic() + max(0.0, float(wait))
        while True:
            if self._try_acquire():
                self._held = True
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(POLL_INTERVAL)

    def release(self):
        """Release the lock if this instance still owns it."""
        if not self._held:
            return
        self._held = False
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict) and data.get("token") != self.token:
                return
        except OSError:
            return
        except ValueError:
            pass
        try:
            os.remove(self.path)
        except OSError:
            pass
