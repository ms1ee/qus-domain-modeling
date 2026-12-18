"""Inter-process file locking using exclusive lock files in temp/.

A lock is acquired by atomically creating temp/<name>.lock (O_CREAT|O_EXCL).
Locks older than the operation timeout are considered stale and are released
automatically. This works identically on Windows, Linux and macOS.
"""

import json
import os
import re
import time
import uuid

from . import paths
from .errors import LockBusy

DEFAULT_TIMEOUT = 60

_UNSAFE = re.compile(r"[^A-Za-z0-9_.-]")


class FileLock:
    """Named inter-process lock. Usable as a context manager."""

    def __init__(self, name, timeout=DEFAULT_TIMEOUT, wait=0.0, busy_message=None):
        self.name = name
        self.timeout = timeout
        self.wait = wait
        self.busy_message = busy_message or (
            f"Resource '{name}' is locked by another process. Please retry later."
        )
        self.path = os.path.join(paths.TEMP_DIR, f"{_UNSAFE.sub('_', name)}.lock")
        self._token = None

    def acquire(self):
        """Try to acquire the lock, waiting up to self.wait seconds. Returns bool."""
        os.makedirs(paths.TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + max(self.wait, 0.0)
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    self._remove_file()
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            token = uuid.uuid4().hex
            try:
                payload = {"token": token, "pid": os.getpid(), "timestamp": time.time()}
                os.write(fd, json.dumps(payload).encode("utf-8"))
            finally:
                os.close(fd)
            self._token = token
            return True

    def release(self):
        """Release the lock if this object currently holds it."""
        if self._token is None:
            return
        token = self._token
        self._token = None
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(data, dict) and data.get("token") == token:
            self._remove_file()

    def _is_stale(self):
        try:
            return time.time() - os.path.getmtime(self.path) > self.timeout
        except OSError:
            return False

    def _remove_file(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def __enter__(self):
        if not self.acquire():
            raise LockBusy(self.busy_message)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
