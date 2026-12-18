"""Cross-platform lock files based on exclusive file creation.

A lock is a file in temp/locks/. It is created with O_EXCL, so only one process
can hold it. A lock whose file is older than the operation timeout is treated as
abandoned and is removed automatically.
"""
import json
import os
import time
from contextlib import contextmanager

from distributed_fs.errors import FSError
from distributed_fs.paths import LOCK_DIR


class FileLock:
    def __init__(self, name, timeout=60.0):
        self.name = name
        self.path = os.path.join(LOCK_DIR, f"{name}.lock")
        self.timeout = float(timeout)
        self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def is_locked(self):
        """Return True if the lock is currently held by someone (not stale)."""
        return os.path.exists(self.path) and not self._is_stale()

    def try_acquire(self):
        os.makedirs(LOCK_DIR, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._is_stale():
                    return False
                try:
                    os.remove(self.path)
                except OSError:
                    return False
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(json.dumps({"pid": os.getpid(), "time": time.time(), "lock": self.name}))
            self._held = True
            return True
        return False

    def acquire(self, wait=0.0, poll=0.05):
        deadline = time.monotonic() + max(0.0, float(wait))
        while True:
            if self.try_acquire():
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(poll)

    def release(self):
        if self._held:
            self._held = False
            try:
                os.remove(self.path)
            except OSError:
                pass


@contextmanager
def acquire_or_raise(name, timeout, wait, message):
    """Hold the named lock for the duration of the block, or raise FSError(message)."""
    lock = FileLock(name, timeout)
    if not lock.acquire(wait=wait):
        raise FSError(message)
    try:
        yield lock
    finally:
        lock.release()
