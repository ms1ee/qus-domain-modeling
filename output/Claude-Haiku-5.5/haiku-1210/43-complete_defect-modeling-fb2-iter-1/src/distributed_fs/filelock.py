"""Cross-platform lock files used for inter-process synchronisation.

A lock is a file created atomically with O_CREAT | O_EXCL inside temp/locks/.
A lock older than the operation timeout is considered abandoned and is removed
automatically so that a crashed process cannot block the system forever.
"""

import json
import os
import re
import time

from distributed_fs.common import (DFSError, LOCKS_DIR, current_client_id,
                                   get_operation_timeout)


class LockError(DFSError):
    """Raised when a lock cannot be acquired."""


class FileLock:
    def __init__(self, resource, owner=None, wait=True, busy_message=None,
                 timeout=None, poll_interval=0.05):
        os.makedirs(LOCKS_DIR, exist_ok=True)
        self.resource = resource
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", resource)
        self.path = os.path.join(LOCKS_DIR, safe + ".lock")
        self.owner = owner or current_client_id()
        self.wait = wait
        self.busy_message = busy_message
        self.timeout = float(timeout) if timeout is not None else get_operation_timeout()
        self.poll_interval = poll_interval
        self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _remove_file(self):
        try:
            os.remove(self.path)
            return True
        except OSError:
            return False

    def acquire(self):
        """Try to acquire the lock. Returns True on success, False if busy."""
        started = time.monotonic()
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale() and self._remove_file():
                    continue
                if not self.wait or time.monotonic() - started >= self.timeout:
                    return False
                time.sleep(self.poll_interval)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"resource": self.resource, "owner": self.owner,
                           "pid": os.getpid(), "acquired_at": time.time()}, fh)
            self._held = True
            return True

    def release(self):
        if self._held:
            self._remove_file()
            self._held = False

    def __enter__(self):
        if not self.acquire():
            raise LockError(self.busy_message or f"Resource is busy: {self.resource}")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
