"""Cross-process lock implemented with exclusive lock files in temp/.

A lock file is created atomically with O_CREAT | O_EXCL. A lock whose file
is older than the timeout is considered abandoned and is removed automatically.
"""
import os
import re
import time

from distributed_fs.paths import TEMP_DIR

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]")


class FileLock:
    """Named inter-process lock."""

    def __init__(self, resource, timeout_seconds=60):
        self.resource = resource
        self.timeout_seconds = timeout_seconds
        self.lock_path = os.path.join(TEMP_DIR, "lock_%s.lock" % _UNSAFE.sub("_", resource))
        self._held = False

    def try_acquire(self, wait_seconds=0.0):
        """Try to acquire the lock, waiting up to wait_seconds. Returns bool."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.time() + max(0.0, wait_seconds)
        while True:
            if self._create():
                return True
            self._break_if_stale()
            if time.time() >= deadline:
                return False
            time.sleep(0.05)

    def _create(self):
        try:
            fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            return False
        try:
            os.write(fd, ("%d %.3f\n" % (os.getpid(), time.time())).encode("ascii"))
        finally:
            os.close(fd)
        self._held = True
        return True

    def _break_if_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.lock_path)
        except OSError:
            return
        if age > self.timeout_seconds:
            try:
                os.remove(self.lock_path)
            except OSError:
                pass

    def release(self):
        """Release the lock if this object holds it."""
        if self._held:
            self._held = False
            try:
                os.remove(self.lock_path)
            except OSError:
                pass
