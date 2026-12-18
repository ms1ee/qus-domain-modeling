"""Cross-platform lock files based on exclusive file creation.

A lock is held while its lock file exists. Lock files older than the stale
threshold (the operation timeout) are considered abandoned and are removed
automatically so that they never block the system forever.
"""

import json
import os
import time

from distributed_fs.errors import ProxyError


class FileLock:
    def __init__(self, lock_path, stale_after=30.0, wait=0.0,
                 busy_message="System is busy, please retry later.", poll=0.05):
        self.lock_path = lock_path
        self.stale_after = float(stale_after)
        self.wait = float(wait)
        self.busy_message = busy_message
        self.poll = poll
        self._held = False

    def acquire(self):
        """Try to acquire the lock, waiting up to self.wait seconds. Returns bool."""
        directory = os.path.dirname(self.lock_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        deadline = time.time() + max(0.0, self.wait)
        while True:
            try:
                fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale() and self._remove_lock():
                    continue
                if time.time() >= deadline:
                    return False
                time.sleep(self.poll)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(json.dumps({"pid": os.getpid(), "acquired": time.time()}))
            self._held = True
            return True

    def release(self):
        if self._held:
            self._remove_lock()
            self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.lock_path)
        except OSError:
            return False
        return age > self.stale_after

    def _remove_lock(self):
        try:
            os.remove(self.lock_path)
            return True
        except OSError:
            return False

    def __enter__(self):
        if not self.acquire():
            raise ProxyError(self.busy_message)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
