"""Cross-platform, lock-file based resource locks with stale-lock expiry."""

import json
import os
import time
from contextlib import contextmanager

from distributed_fs.errors import FileBusyError
from distributed_fs.fsutils import sanitize
from distributed_fs.paths import TEMP_DIR

POLL_INTERVAL = 0.05


class FileLock:
    """Exclusive lock implemented with O_CREAT|O_EXCL lock files in temp/.

    Lock files older than stale_after seconds are considered abandoned and
    are removed automatically.
    """

    def __init__(self, resource, timeout=0.0, stale_after=60.0):
        self.resource = resource
        self.path = os.path.join(TEMP_DIR, sanitize(resource) + ".lock")
        self.timeout = float(timeout)
        self.stale_after = float(stale_after)
        self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.stale_after

    def _remove_quietly(self):
        try:
            os.remove(self.path)
            return True
        except OSError:
            return False

    def acquire(self):
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale() and self._remove_quietly():
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(POLL_INTERVAL)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(json.dumps({
                    "pid": os.getpid(),
                    "resource": self.resource,
                    "time": time.time(),
                }))
            self._held = True
            return True

    def release(self):
        if self._held:
            self._remove_quietly()
            self._held = False


@contextmanager
def file_lock(resource, timeout=0.0, stale_after=60.0, busy_message=None):
    """Context manager that raises FileBusyError if the lock cannot be obtained."""
    lock = FileLock(resource, timeout=timeout, stale_after=stale_after)
    if not lock.acquire():
        raise FileBusyError(busy_message)
    try:
        yield lock
    finally:
        lock.release()
