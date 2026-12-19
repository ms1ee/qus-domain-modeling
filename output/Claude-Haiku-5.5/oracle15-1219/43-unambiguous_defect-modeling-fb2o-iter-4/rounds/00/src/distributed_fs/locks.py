"""Cross-process lock files kept in temp/ (portable: uses O_EXCL)."""
import contextlib
import json
import os
import re
import time
import uuid

from distributed_fs import paths


class LockBusyError(Exception):
    pass


def _lock_path(resource):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", resource)
    return os.path.join(paths.TEMP_DIR, safe + ".lock")


class FileLock:
    POLL_INTERVAL = 0.05

    def __init__(self, resource, timeout_seconds=30):
        self.resource = resource
        self.path = _lock_path(resource)
        self.timeout_seconds = timeout_seconds
        self._token = None

    def acquire(self, wait_seconds=0.0):
        os.makedirs(paths.TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + max(0.0, float(wait_seconds))
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._remove_if_stale():
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(self.POLL_INTERVAL)
                continue
            token = uuid.uuid4().hex
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({
                    "token": token,
                    "resource": self.resource,
                    "pid": os.getpid(),
                    "acquired_at": time.time(),
                }, handle)
            self._token = token
            return True

    def _remove_if_stale(self):
        """Remove the lock file if it has been held longer than the timeout."""
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                acquired_at = float(json.load(handle).get("acquired_at", 0))
        except (AttributeError, TypeError, ValueError, OSError):
            try:
                acquired_at = os.path.getmtime(self.path)
            except OSError:
                return True
        if time.time() - acquired_at <= self.timeout_seconds:
            return False
        try:
            os.remove(self.path)
        except OSError:
            pass
        return True

    def release(self):
        if self._token is None:
            return
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                info = json.load(handle)
            if isinstance(info, dict) and info.get("token") == self._token:
                os.remove(self.path)
        except (OSError, ValueError):
            pass
        self._token = None


@contextlib.contextmanager
def hold(resource, timeout_seconds=30, wait=False):
    """Hold a named lock. wait=True polls up to timeout_seconds."""
    lock = FileLock(resource, timeout_seconds)
    if not lock.acquire(timeout_seconds if wait else 0):
        raise LockBusyError(resource)
    try:
        yield lock
    finally:
        lock.release()
