"""Inter-process file locking.

Locks are created atomically with O_CREAT | O_EXCL, which works identically on
Windows, Linux and macOS. A lock whose file is older than the operation timeout
is considered abandoned and is broken automatically.
"""

import json
import os
import time

from distributed_fs.config import OPERATION_TIMEOUT_SECONDS


class FileLock:
    """Exclusive, timeout-aware lock backed by a lock file."""

    def __init__(self, path, owner, timeout=OPERATION_TIMEOUT_SECONDS):
        self.path = path
        self.owner = owner
        self.timeout = timeout
        self.held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except FileNotFoundError:
            return False
        return age > self.timeout

    def _break_stale(self):
        try:
            os.remove(self.path)
        except FileNotFoundError:
            return True
        except OSError:
            return False
        return True

    def acquire(self, wait=0.0):
        """Try to take the lock, waiting up to ``wait`` seconds. Returns bool."""
        deadline = time.time() + wait
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale() and self._break_stale():
                    continue
                if time.time() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(
                    {"owner": self.owner, "pid": os.getpid(), "acquired_at": time.time()},
                    handle,
                )
            self.held = True
            return True

    def release(self):
        """Release the lock if this object holds it."""
        if not self.held:
            return
        self.held = False
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass
