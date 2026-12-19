"""File-based inter-process locks using exclusive lock files with timeout recovery."""

import json
import os
import time
import uuid
from contextlib import contextmanager

from distributed_fs.common import LOCKS_DIR
from distributed_fs.errors import FileBusy

POLL_INTERVAL = 0.05


class LockManager:
    """Named locks shared between processes through lock files in temp/locks/."""

    def __init__(self, timeout=30, lock_dir=LOCKS_DIR):
        self.timeout = float(timeout)
        self.lock_dir = lock_dir

    def _lock_path(self, resource):
        safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in resource)
        return os.path.join(self.lock_dir, safe + ".lock")

    def _is_stale(self, path):
        """A lock older than the operation timeout is considered abandoned."""
        try:
            with open(path, "r", encoding="utf-8") as handle:
                info = json.load(handle)
            return time.time() - float(info["acquired_at"]) > self.timeout
        except (OSError, ValueError, KeyError, TypeError):
            pass
        try:
            return time.time() - os.path.getmtime(path) > self.timeout
        except OSError:
            return False

    @staticmethod
    def _remove(path):
        try:
            os.remove(path)
        except OSError:
            pass

    def try_acquire(self, resource):
        """Try once to acquire the lock; return an ownership token or None."""
        os.makedirs(self.lock_dir, exist_ok=True)
        path = self._lock_path(resource)
        token = uuid.uuid4().hex
        for _ in range(2):
            try:
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._is_stale(path):
                    return None
                self._remove(path)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "resource": resource,
                        "token": token,
                        "pid": os.getpid(),
                        "acquired_at": time.time(),
                    },
                    handle,
                )
            return token
        return None

    def acquire(self, resource, wait=0.0):
        """Acquire the lock, retrying for up to `wait` seconds. Returns token or None."""
        deadline = time.monotonic() + max(0.0, float(wait))
        while True:
            token = self.try_acquire(resource)
            if token is not None:
                return token
            if time.monotonic() >= deadline:
                return None
            time.sleep(POLL_INTERVAL)

    def release(self, resource, token):
        """Release the lock if the token matches the current holder."""
        path = self._lock_path(resource)
        try:
            with open(path, "r", encoding="utf-8") as handle:
                info = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(info, dict) and info.get("token") == token:
            self._remove(path)

    @contextmanager
    def hold(self, resource, wait=0.0, busy_message="Resource is busy. Please retry later."):
        """Context manager that holds the lock or raises FileBusy."""
        token = self.acquire(resource, wait)
        if token is None:
            raise FileBusy(busy_message)
        try:
            yield token
        finally:
            self.release(resource, token)
