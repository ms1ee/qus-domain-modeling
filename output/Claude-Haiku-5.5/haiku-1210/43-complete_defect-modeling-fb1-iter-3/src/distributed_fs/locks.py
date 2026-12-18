"""File-based locks used for inter-process synchronization.

A lock is represented by an exclusively created lock file in temp/. Locks older
than the operation timeout are considered abandoned and are removed automatically.
"""
import json
import os
import time
from contextlib import contextmanager

from distributed_fs.common import (
    DEFAULT_OPERATION_TIMEOUT,
    FSError,
    now_iso,
    safe_resource_name,
)
from distributed_fs.paths import TEMP_DIR


class FileLock:
    POLL_INTERVAL = 0.05

    def __init__(self, resource, timeout=DEFAULT_OPERATION_TIMEOUT):
        self.resource = str(resource)
        self.timeout = timeout
        self.path = os.path.join(TEMP_DIR, safe_resource_name(self.resource) + ".lock")
        self._held = False

    @property
    def held(self):
        return self._held

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _remove_file(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def acquire(self, wait_seconds=0.0):
        """Try to acquire the lock, waiting up to wait_seconds. Returns True on success."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + max(0.0, wait_seconds)
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    # Automatic release of a lock held longer than the timeout.
                    self._remove_file()
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(self.POLL_INTERVAL)
                continue
            try:
                payload = {"resource": self.resource, "pid": os.getpid(), "acquired_at": now_iso()}
                os.write(fd, json.dumps(payload).encode("utf-8"))
            finally:
                os.close(fd)
            self._held = True
            return True

    def release(self):
        if self._held:
            self._remove_file()
            self._held = False


@contextmanager
def locked(resource, busy_message, wait_seconds=0.0, timeout=DEFAULT_OPERATION_TIMEOUT):
    lock = FileLock(resource, timeout)
    if not lock.acquire(wait_seconds):
        raise FSError(busy_message)
    try:
        yield lock
    finally:
        lock.release()
