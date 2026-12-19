"""Inter-process locks built on exclusive file creation (works on all platforms).

A lock is a file in temp/locks/. A lock whose file is older than the operation
timeout is considered abandoned and is removed automatically.
"""
import json
import os
import time
from contextlib import contextmanager

from distributed_fs.config import LOCKS_DIR
from distributed_fs.errors import LockBusyError

POLL_INTERVAL = 0.05


def _safe_name(resource):
    return "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in resource)


class FileLock:
    def __init__(self, resource, stale_after):
        os.makedirs(LOCKS_DIR, exist_ok=True)
        self.resource = resource
        self.path = os.path.join(LOCKS_DIR, _safe_name(resource) + ".lock")
        self.stale_after = stale_after
        self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.stale_after

    def acquire(self, wait_seconds=0.0):
        deadline = time.monotonic() + wait_seconds
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    removed = False
                    try:
                        os.remove(self.path)
                        removed = True
                    except OSError:
                        pass
                    if removed:
                        continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(POLL_INTERVAL)
                continue
            info = {"resource": self.resource, "pid": os.getpid(), "acquired_at": time.time()}
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(info, handle)
            self._held = True
            return True

    def release(self):
        if self._held:
            self._held = False
            try:
                os.remove(self.path)
            except OSError:
                pass


@contextmanager
def locked(resource, stale_after, wait_seconds=0.0, message=None):
    """Hold the named lock for the duration of the with-block."""
    lock = FileLock(resource, stale_after)
    if not lock.acquire(wait_seconds):
        raise LockBusyError(message)
    try:
        yield lock
    finally:
        lock.release()
