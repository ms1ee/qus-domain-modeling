"""Cross-platform exclusive lock based on atomic lock-file creation.

Lock files live in temp/ and are named after the resource. A lock whose
file is older than the timeout is considered stale and is broken automatically.
"""

import os
import time

from distributed_fs.paths import TEMP_DIR

DEFAULT_TIMEOUT = 30


class LockTimeout(Exception):
    """Raised when a blocking acquire does not succeed within the timeout."""


def _safe_name(name):
    return "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in name)


class FileLock:
    """Exclusive lock identified by a resource name."""

    POLL_INTERVAL = 0.05

    def __init__(self, name, timeout=DEFAULT_TIMEOUT):
        os.makedirs(TEMP_DIR, exist_ok=True)
        self.name = name
        self.timeout = timeout
        self.path = os.path.join(TEMP_DIR, f"lock_{_safe_name(name)}.lock")
        self._held = False

    def _create(self):
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        try:
            os.write(fd, f"{os.getpid()} {time.time()}".encode("utf-8"))
        finally:
            os.close(fd)
        self._held = True
        return True

    def _break_if_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except FileNotFoundError:
            return
        if age > self.timeout:
            try:
                os.remove(self.path)
            except FileNotFoundError:
                pass

    def try_acquire(self):
        """Try to acquire the lock once without waiting. Returns True on success."""
        if self._create():
            return True
        self._break_if_stale()
        return self._create()

    def acquire(self):
        """Acquire the lock, waiting up to the timeout."""
        deadline = time.time() + self.timeout
        while True:
            if self.try_acquire():
                return
            if time.time() >= deadline:
                raise LockTimeout(f"Timed out waiting for lock '{self.name}'.")
            time.sleep(self.POLL_INTERVAL)

    def release(self):
        """Release the lock if this object holds it."""
        if self._held:
            try:
                os.remove(self.path)
            except FileNotFoundError:
                pass
            self._held = False

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
