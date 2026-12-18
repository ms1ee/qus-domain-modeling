"""File-based cross-process locks using exclusive lock files.

A lock is a file created with O_CREAT | O_EXCL inside temp/. Locks older
than the timeout are considered abandoned and are removed automatically.
This works identically on Windows, Linux and macOS.
"""
import json
import os
import time

from distributed_fs.errors import LockBusyError
from distributed_fs.paths import lock_file_path


class FileLock:
    """Exclusive, named, cross-process lock."""

    POLL_INTERVAL = 0.05

    def __init__(self, name, timeout=30.0, wait=True):
        self.name = name
        self.path = lock_file_path(name)
        self.timeout = float(timeout)
        self.wait = wait
        self._held = False

    def acquire(self):
        """Acquire the lock, waiting up to the timeout if wait is True."""
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        deadline = time.monotonic() + (self.timeout if self.wait else 0.0)
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._remove_if_stale():
                    continue
                if time.monotonic() >= deadline:
                    raise LockBusyError(
                        f"Resource '{self.name}' is locked by another process."
                    )
                time.sleep(self.POLL_INTERVAL)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"pid": os.getpid(), "acquired_at": time.time()}, handle)
            self._held = True
            return self

    def _remove_if_stale(self):
        """Remove the lock file if it has exceeded the timeout."""
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return True
        if age <= self.timeout:
            return False
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass
        except OSError:
            return False
        return True

    def release(self):
        """Release the lock if held by this object."""
        if self._held:
            self._held = False
            try:
                os.remove(self.path)
            except FileNotFoundError:
                pass
            except OSError:
                pass

    def __enter__(self):
        return self.acquire()

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


def is_locked(name, timeout):
    """Return True if a non-stale lock with this name currently exists."""
    path = lock_file_path(name)
    try:
        age = time.time() - os.path.getmtime(path)
    except OSError:
        return False
    return age <= float(timeout)
