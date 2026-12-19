"""Cross-platform inter-process file locks.

The lock is an exclusively created lock file (O_CREAT | O_EXCL), which behaves
identically on Windows, Linux and macOS. Locks older than the timeout are
treated as abandoned and are removed automatically.
"""

import contextlib
import json
import os
import time

from distributed_fs.errors import FSError

DEFAULT_TIMEOUT = 60.0


class FileLock:
    def __init__(self, path, timeout=DEFAULT_TIMEOUT):
        self.path = path
        self.timeout = timeout
        self.held = False

    def _is_stale(self):
        try:
            return time.time() - os.path.getmtime(self.path) > self.timeout
        except OSError:
            return False

    def acquire(self):
        """Try to take the lock without blocking. Returns True on success."""
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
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
                handle.write(json.dumps({"pid": os.getpid(), "time": time.time()}))
            self.held = True
            return True
        return False

    def release(self):
        if self.held:
            self.held = False
            try:
                os.remove(self.path)
            except OSError:
                pass

    def __enter__(self):
        if not self.acquire():
            raise FSError("Resource is locked by another process. Please retry later.")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


@contextlib.contextmanager
def locked(path, timeout=DEFAULT_TIMEOUT, wait=5.0):
    """Acquire a lock, waiting up to `wait` seconds before failing."""
    lock = FileLock(path, timeout)
    deadline = time.time() + wait
    while not lock.acquire():
        if time.time() >= deadline:
            raise FSError("System busy, please retry later.")
        time.sleep(0.05)
    try:
        yield lock
    finally:
        lock.release()
