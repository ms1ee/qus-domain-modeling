"""File-based locks used for inter-process synchronisation.

A lock is represented by an exclusively created file in temp/locks/.
Creation with O_EXCL is atomic on Windows, Linux and macOS. A lock whose
file is older than the operation timeout is considered abandoned and is
released automatically.
"""
import contextlib
import json
import os
import re
import time

from distributed_fs.errors import FSError
from distributed_fs.paths import LOCK_DIR

_UNSAFE = re.compile(r"[^A-Za-z0-9_.-]")


def lock_file_path(resource):
    """Return the lock file path for a resource name."""
    return os.path.join(LOCK_DIR, _UNSAFE.sub("_", resource) + ".lock")


class FileLock:
    """An exclusive, timeout-aware lock backed by a lock file."""

    def __init__(self, resource, owner, timeout=30.0, wait=0.0):
        self.resource = resource
        self.owner = owner
        self.timeout = float(timeout)
        self.wait = float(wait)
        self.path = lock_file_path(resource)
        self.held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _remove_quietly(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def acquire(self):
        """Try to acquire the lock, waiting up to ``wait`` seconds. Returns bool."""
        os.makedirs(LOCK_DIR, exist_ok=True)
        deadline = time.monotonic() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    self._remove_quietly()
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "resource": self.resource,
                        "owner": self.owner,
                        "pid": os.getpid(),
                        "acquired_at": time.time(),
                        "timeout": self.timeout,
                    },
                    handle,
                )
            self.held = True
            return True

    def release(self):
        """Release the lock if this object holds it."""
        if self.held:
            self._remove_quietly()
            self.held = False


@contextlib.contextmanager
def exclusive(resource, owner, timeout=30.0, wait=0.0):
    """Context manager that holds an exclusive lock for the duration of the block."""
    lock = FileLock(resource, owner, timeout, wait)
    if not lock.acquire():
        raise FSError("Resource is busy, please retry later.")
    try:
        yield lock
    finally:
        lock.release()
