"""Lock files in temp/ used for inter-process synchronization.

A lock is held by exclusively creating temp/lock_<resource>.lock. Locks older
than the operation timeout are considered abandoned and are removed.
"""
import json
import os
import re
import time

from distributed_fs.paths import TEMP_DIR


class FileLock:
    def __init__(self, resource, timeout=30):
        self.resource = resource
        self.timeout = timeout
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", resource)
        self.path = os.path.join(TEMP_DIR, f"lock_{safe_name}.lock")
        self._fd = None

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def try_acquire(self):
        """Try once to acquire the lock. Returns True on success."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if self._is_stale():
                try:
                    os.remove(self.path)
                except OSError:
                    pass
            return False
        info = {
            "resource": self.resource,
            "owner_pid": os.getpid(),
            "acquired_at": time.time(),
            "timeout_seconds": self.timeout,
        }
        os.write(fd, json.dumps(info).encode("utf-8"))
        self._fd = fd
        return True

    def acquire(self, wait=0.0):
        """Acquire the lock, waiting up to `wait` seconds. Returns True on success."""
        deadline = time.time() + wait
        while True:
            if self.try_acquire():
                return True
            if time.time() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None
            try:
                os.remove(self.path)
            except OSError:
                pass
