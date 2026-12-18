"""Inter-process file locks identified by resource names.

A lock is an exclusively created lock file in temp/locks/. A lock whose file
is older than the operation timeout is considered abandoned and is reclaimed,
so a crashed process cannot block the system forever.
"""

import json
import os
import re
import time

from distributed_fs import paths
from distributed_fs.errors import DFSError

_UNSAFE = re.compile(r"[^A-Za-z0-9_.-]")


def lock_file_path(resource_name):
    """Return the lock file path for a resource name."""
    return os.path.join(paths.LOCK_DIR, _UNSAFE.sub("_", resource_name) + ".lock")


class FileLock:
    POLL_INTERVAL = 0.05

    def __init__(self, resource_name, timeout_seconds=30.0, wait_seconds=0.0):
        self.resource_name = resource_name
        self.path = lock_file_path(resource_name)
        self.timeout_seconds = float(timeout_seconds)
        self.wait_seconds = float(wait_seconds)
        self._held = False

    @property
    def held(self):
        return self._held

    def acquire(self):
        """Try to acquire the lock, waiting up to wait_seconds. Returns bool."""
        if self._held:
            return True
        os.makedirs(paths.LOCK_DIR, exist_ok=True)
        deadline = time.monotonic() + self.wait_seconds
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._reclaim_if_expired():
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(self.POLL_INTERVAL)
                continue
            try:
                payload = {
                    "resource": self.resource_name,
                    "pid": os.getpid(),
                    "acquired_at": time.time(),
                }
                os.write(fd, json.dumps(payload).encode("utf-8"))
            finally:
                os.close(fd)
            self._held = True
            return True

    def _reclaim_if_expired(self):
        """Remove the lock file if it has exceeded the timeout. Returns True if retry is useful."""
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return True
        if age <= self.timeout_seconds:
            return False
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass
        except OSError:
            return False
        return True

    def release(self):
        if not self._held:
            return
        self._held = False
        try:
            os.remove(self.path)
        except OSError:
            pass

    def __enter__(self):
        if not self.acquire():
            raise DFSError("File is being written by another process, please retry later.")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
