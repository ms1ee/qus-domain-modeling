"""Cross-platform lock files used for inter-process synchronization.

A lock is acquired by atomically creating the lock file (O_CREAT | O_EXCL).
A lock whose file is older than the operation timeout is considered stale and
is released automatically.
"""
import json
import os
import time

from distributed_fs.errors import DFSError

DEFAULT_BUSY_MESSAGE = "Resource is busy, please retry later."


class FileLock:
    POLL_INTERVAL = 0.05

    def __init__(self, path, timeout=30.0, wait=0.0, busy_message=DEFAULT_BUSY_MESSAGE):
        self.path = path
        self.timeout = float(timeout)
        self.wait = float(wait)
        self.busy_message = busy_message
        self._held = False

    def acquire(self, wait=None):
        """Try to acquire the lock, waiting up to `wait` seconds. Returns True on success."""
        if wait is None:
            wait = self.wait
        deadline = time.monotonic() + float(wait)
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            except FileExistsError:
                if self._break_if_stale():
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(self.POLL_INTERVAL)
                continue
            try:
                payload = json.dumps({"pid": os.getpid(), "acquired_at": time.time()})
                os.write(fd, payload.encode("utf-8"))
            finally:
                os.close(fd)
            self._held = True
            return True

    def _break_if_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return True
        if age <= self.timeout:
            return False
        try:
            os.remove(self.path)
        except OSError:
            pass
        return True

    def release(self):
        if self._held:
            try:
                os.remove(self.path)
            except OSError:
                pass
            self._held = False

    def __enter__(self):
        if not self.acquire():
            raise DFSError(self.busy_message)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
