"""File-based resource locks shared between processes.

A lock is an exclusively created file in temp/. Locks older than the
operation timeout are considered abandoned and are removed automatically.
"""
import json
import os
import time

from distributed_fs import paths
from distributed_fs.errors import LockBusyError


def safe_name(name):
    """Turn an arbitrary resource name into a safe file name fragment."""
    return "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in name)


class ResourceLock:
    """Exclusive inter-process lock identified by a resource name."""

    def __init__(self, resource, timeout=30.0, wait=True, poll_interval=0.05):
        self.resource = resource
        self.path = os.path.join(paths.TEMP_DIR, safe_name(resource) + ".lock")
        self.timeout = float(timeout)
        self.wait = wait
        self.poll_interval = poll_interval
        self._held = False

    def acquire(self):
        os.makedirs(paths.TEMP_DIR, exist_ok=True)
        deadline = time.time() + self.timeout
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._break_if_stale():
                    continue
                if not self.wait or time.time() >= deadline:
                    raise LockBusyError("Resource is busy, please retry later.")
                time.sleep(self.poll_interval)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(
                    {"pid": os.getpid(), "acquired_at": time.time(), "resource": self.resource},
                    handle,
                )
            self._held = True
            return self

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
            self._held = False
            try:
                os.remove(self.path)
            except OSError:
                pass

    def __enter__(self):
        return self.acquire()

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
