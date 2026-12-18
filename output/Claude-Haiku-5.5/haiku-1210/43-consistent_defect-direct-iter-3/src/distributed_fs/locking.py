"""Cross-platform lock files based on exclusive file creation (O_CREAT|O_EXCL).

A lock whose file is older than the timeout is considered stale and is removed
automatically, so a crashed process cannot block the system forever.
"""

import os
import time
from contextlib import contextmanager

from distributed_fs.errors import FSError


def _remove_quietly(path):
    try:
        os.remove(path)
    except OSError:
        pass


class FileLock:
    """A non-reentrant lock implemented as an exclusively-created file."""

    def __init__(self, path, timeout=60.0):
        self.path = path
        self.timeout = float(timeout)
        self.held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return True
        return age > self.timeout

    def try_acquire(self):
        """Try to acquire the lock once without blocking. Returns True on success."""
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._is_stale():
                    return False
                _remove_quietly(self.path)
                continue
            try:
                os.write(fd, f"{os.getpid()} {time.time():.6f}\n".encode("ascii"))
            finally:
                os.close(fd)
            self.held = True
            return True
        return False

    def acquire_wait(self, wait=5.0):
        """Retry acquisition for up to `wait` seconds."""
        deadline = time.time() + wait
        while True:
            if self.try_acquire():
                return True
            if time.time() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self.held:
            _remove_quietly(self.path)
            self.held = False


@contextmanager
def guard(lock_path, wait=5.0, stale=60.0):
    """Hold a lock file for the duration of a with-block."""
    lock = FileLock(lock_path, timeout=stale)
    if not lock.acquire_wait(wait):
        raise FSError("System configuration is busy. Please retry later.")
    try:
        yield
    finally:
        lock.release()
