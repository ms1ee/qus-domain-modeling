"""Cross-platform file lock implemented with exclusive lock files.

A lock is acquired by atomically creating a lock file in the temp/
directory (O_CREAT | O_EXCL). Locks whose age exceeds the operation
timeout are considered stale and are removed automatically.
"""
import json
import os
import re
import time


class FileLock:
    """Exclusive inter-process lock identified by a resource name."""

    def __init__(self, resource, lock_dir, timeout_seconds):
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", resource)
        self.resource = resource
        self.lock_dir = lock_dir
        self.path = os.path.join(lock_dir, safe_name + ".lock")
        self.timeout_seconds = timeout_seconds
        self.acquired = False
        self._fd = None

    def is_stale(self):
        """Return True if the lock file is older than the timeout."""
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout_seconds

    def acquire(self, wait_seconds=0.0):
        """Try to acquire the lock, waiting up to ``wait_seconds``."""
        deadline = time.time() + wait_seconds
        while True:
            if self._try_create():
                return True
            if time.time() >= deadline:
                return False
            time.sleep(0.05)

    def _try_create(self):
        os.makedirs(self.lock_dir, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self.is_stale():
                    return False
                self._remove_quietly()
                continue
            payload = {
                "pid": os.getpid(),
                "resource": self.resource,
                "acquired_time": time.time(),
                "timeout_seconds": self.timeout_seconds,
            }
            try:
                os.write(fd, json.dumps(payload).encode("utf-8"))
            except OSError:
                pass
            self._fd = fd
            self.acquired = True
            return True
        return False

    def release(self):
        """Release the lock if held."""
        if not self.acquired:
            return
        try:
            if self._fd is not None:
                os.close(self._fd)
        except OSError:
            pass
        self._fd = None
        self.acquired = False
        self._remove_quietly()

    def _remove_quietly(self):
        try:
            os.remove(self.path)
        except OSError:
            pass
