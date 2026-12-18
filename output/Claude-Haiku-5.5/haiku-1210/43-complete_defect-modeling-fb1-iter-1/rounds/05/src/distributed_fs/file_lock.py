"""Portable lock-file based locking with stale-lock timeout.

A lock is acquired by exclusively creating temp/locks/<name>.lock. A lock file
older than the operation timeout is considered abandoned and is removed.
"""
import json
import os
import time
import uuid

from distributed_fs import paths
from distributed_fs.errors import FSError


class FileLock:
    POLL_INTERVAL = 0.05

    def __init__(self, name, timeout=30):
        self.name = name
        self.timeout = float(timeout)
        self.path = os.path.join(paths.LOCKS_DIR, f"{name}.lock")
        self.token = uuid.uuid4().hex
        self.held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _remove(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def try_acquire(self):
        """Try once to acquire the lock without waiting."""
        os.makedirs(paths.LOCKS_DIR, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._is_stale():
                    return False
                self._remove()
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({
                    "token": self.token,
                    "pid": os.getpid(),
                    "acquiredAt": time.time(),
                    "timeout": self.timeout,
                }, handle)
            self.held = True
            return True
        return False

    def acquire(self, wait=0.0):
        """Acquire the lock, polling for up to `wait` seconds."""
        deadline = time.time() + wait
        while True:
            if self.try_acquire():
                return True
            if time.time() >= deadline:
                return False
            time.sleep(self.POLL_INTERVAL)

    def release(self):
        """Release the lock only if this object still owns it."""
        if not self.held:
            return
        self.held = False
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                info = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(info, dict) and info.get("token") == self.token:
            self._remove()


def run_locked(name, timeout, fn, busy_message, wait=0.0):
    """Run fn while holding the named lock; raise FSError(busy_message) if busy."""
    lock = FileLock(name, timeout)
    if not lock.acquire(wait):
        raise FSError(busy_message)
    try:
        return fn()
    finally:
        lock.release()
