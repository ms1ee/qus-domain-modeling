"""File based resource locks (cross-platform, using exclusive lock files)."""

import os
import re
import time

from distributed_fs.errors import FSError
from distributed_fs.paths import TEMP_DIR

_UNSAFE_CHARS = re.compile(r"[^A-Za-z0-9._-]")
_POLL_INTERVAL = 0.05


class ResourceLock:
    """Exclusive lock identified by a resource name.

    The lock is a file created with O_EXCL inside temp/. A lock file older than
    timeout_seconds is considered abandoned and is removed automatically.
    """

    def __init__(self, resource_name, timeout_seconds=30, wait_seconds=0.0,
                 busy_message="Resource is busy. Please retry later."):
        self.resource_name = resource_name
        self.timeout_seconds = timeout_seconds
        self.wait_seconds = wait_seconds
        self.busy_message = busy_message
        self.lock_path = os.path.join(TEMP_DIR, "%s.lock" % _UNSAFE_CHARS.sub("_", resource_name))
        self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.lock_path)
        except OSError:
            return False
        return age > self.timeout_seconds

    def _remove_quietly(self):
        try:
            os.remove(self.lock_path)
            return True
        except OSError:
            return False

    def acquire(self):
        """Try to acquire the lock, waiting up to wait_seconds. Returns True on success."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.time() + self.wait_seconds
        while True:
            try:
                fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale() and self._remove_quietly():
                    continue
                if time.time() >= deadline:
                    return False
                time.sleep(_POLL_INTERVAL)
                continue
            try:
                payload = "pid=%d resource=%s acquired=%.3f\n" % (
                    os.getpid(), self.resource_name, time.time())
                os.write(fd, payload.encode("utf-8"))
            finally:
                os.close(fd)
            self._held = True
            return True

    def release(self):
        if self._held:
            self._remove_quietly()
            self._held = False

    def __enter__(self):
        if not self.acquire():
            raise FSError(self.busy_message)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
