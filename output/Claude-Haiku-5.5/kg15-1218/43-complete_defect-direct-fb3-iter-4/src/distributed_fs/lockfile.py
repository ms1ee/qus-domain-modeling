"""Cross-process lock files stored under temp/locks/.

A lock is acquired by creating its lock file exclusively (O_CREAT | O_EXCL),
which works identically on Windows, Linux and macOS. A lock whose file is
older than the operation timeout is considered abandoned and is released
automatically.
"""
import json
import os
import re
import time
from contextlib import contextmanager

from distributed_fs.errors import FSError
from distributed_fs.paths import LOCKS_DIR

SYSTEM_BUSY_MESSAGE = "System is busy, please retry later."


class LockFile:
    def __init__(self, resource, timeout):
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", resource)
        self.path = os.path.join(LOCKS_DIR, safe_name + ".lock")
        self.timeout = float(timeout)
        self.held = False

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

    def try_acquire(self):
        """Try once to take the lock. Returns True on success."""
        os.makedirs(LOCKS_DIR, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._is_stale():
                    return False
                # Operation timed out: automatically release the stale lock.
                self._remove_file()
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"pid": os.getpid(), "acquired": time.time()}, handle)
            self.held = True
            return True
        return False

    def acquire(self, wait=0.0):
        """Acquire the lock, retrying for up to ``wait`` seconds."""
        deadline = time.time() + wait
        while True:
            if self.try_acquire():
                return True
            if time.time() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self.held:
            self._remove_file()
            self.held = False


@contextmanager
def locked(resource, timeout, wait=0.0, busy_message=SYSTEM_BUSY_MESSAGE):
    """Context manager holding the named lock; raises FSError if unavailable."""
    lock = LockFile(resource, timeout)
    if not lock.acquire(wait):
        raise FSError(busy_message)
    try:
        yield lock
    finally:
        lock.release()
