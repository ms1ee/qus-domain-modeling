"""Cross-platform lock files based on O_CREAT | O_EXCL, with stale-lock timeout."""

import os
import re
import time

from distributed_fs import settings


class FileLock:
    """Named inter-process lock stored as a file in temp/locks/.

    A lock older than ``stale_after`` seconds is considered abandoned and is
    released automatically.
    """

    POLL_INTERVAL = 0.05

    def __init__(self, resource_name, stale_after=None, wait_timeout=0.0):
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", resource_name)
        self.path = os.path.join(settings.LOCK_DIR, safe + ".lock")
        if stale_after is None:
            stale_after = settings.DEFAULT_OPERATION_TIMEOUT
        self.stale_after = float(stale_after)
        self.wait_timeout = float(wait_timeout)
        self._fd = None

    def acquire(self):
        """Try to acquire the lock; wait up to wait_timeout seconds. Returns bool."""
        os.makedirs(settings.LOCK_DIR, exist_ok=True)
        deadline = time.monotonic() + self.wait_timeout
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._expired():
                    self._remove()
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(self.POLL_INTERVAL)
                continue
            try:
                os.write(fd, "{} {:.3f}".format(os.getpid(), time.time()).encode("utf-8"))
            except OSError:
                pass
            self._fd = fd
            return True

    def _expired(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return True
        return age > self.stale_after

    def _remove(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def release(self):
        """Release the lock if held by this object."""
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None
            self._remove()
