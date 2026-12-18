"""Cross-platform lock-file based resource locking (standard library only).

A lock is a file created with O_CREAT | O_EXCL inside temp/. Its name is derived
from the resource name. Locks older than the operation timeout are considered
abandoned and are removed automatically.
"""

import hashlib
import json
import os
import time
import uuid
from contextlib import contextmanager

from distributed_fs.errors import LockBusyError
from distributed_fs.paths import TEMP_DIR


class FileLock:
    def __init__(self, resource, owner_id, timeout_seconds=30):
        self.resource = resource
        self.owner_id = owner_id
        self.timeout_seconds = max(1, int(timeout_seconds))
        self.token = uuid.uuid4().hex
        digest = hashlib.sha1(resource.encode("utf-8")).hexdigest()
        self.path = os.path.join(TEMP_DIR, f"lock_{digest}.lock")
        self.held = False

    def acquire(self, wait_seconds=0.0, poll_interval=0.05):
        """Try to take the lock, waiting up to wait_seconds. Returns True on success."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.time() + wait_seconds
        while True:
            if self._try_create():
                return True
            if self._remove_if_expired():
                continue
            if time.time() >= deadline:
                return False
            time.sleep(poll_interval)

    def _try_create(self):
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "resource": self.resource,
                    "owner_client_id": self.owner_id,
                    "token": self.token,
                    "acquired_at": time.time(),
                    "timeout_seconds": self.timeout_seconds,
                },
                handle,
            )
        self.held = True
        return True

    def _remove_if_expired(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except FileNotFoundError:
            return True
        if age <= self.timeout_seconds:
            return False
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass
        return True

    def release(self):
        """Release the lock if this object still owns it."""
        if not self.held:
            return
        self.held = False
        info = None
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                info = json.load(handle)
        except (OSError, ValueError):
            info = None
        if isinstance(info, dict) and info.get("token") != self.token:
            return
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass


@contextmanager
def resource_lock(resource, owner_id, timeout_seconds=30, wait_seconds=0.0,
                  busy_message="Resource is busy, please retry later."):
    """Context manager that holds the lock for resource or raises LockBusyError."""
    lock = FileLock(resource, owner_id, timeout_seconds)
    if not lock.acquire(wait_seconds):
        raise LockBusyError(busy_message)
    try:
        yield lock
    finally:
        lock.release()
