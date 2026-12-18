"""Cross-process file locks based on exclusive lock files in temp/.

A lock is held while its lock file exists. Lock files older than the
stale threshold (the operation timeout, 30 seconds) are considered abandoned
and are automatically removed.
"""
import json
import os
import re
import time

from distributed_fs.errors import FSError
from distributed_fs.paths import TEMP_DIR

LOCK_STALE_SECONDS = 30.0
DEFAULT_WAIT_SECONDS = 30.0
POLL_INTERVAL_SECONDS = 0.05

_UNSAFE = re.compile(r"[^A-Za-z0-9_.-]")


def safe_name(text):
    return _UNSAFE.sub("_", str(text))


class FileLock:
    """Inter-process lock identified by a resource name."""

    def __init__(self, resource, stale_after=LOCK_STALE_SECONDS):
        self.resource = resource
        self.stale_after = float(stale_after)
        self.path = os.path.join(TEMP_DIR, f"lock_{safe_name(resource)}.lock")
        self.held = False

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to `wait` seconds. Returns bool."""
        deadline = time.monotonic() + max(0.0, float(wait))
        while True:
            if self._try_create():
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(POLL_INTERVAL_SECONDS)

    def _try_create(self):
        try:
            os.makedirs(TEMP_DIR, exist_ok=True)
        except OSError:
            return False
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._remove_if_stale():
                    return False
                continue
            except OSError:
                return False
            try:
                payload = {"resource": self.resource, "pid": os.getpid(), "time": time.time()}
                os.write(fd, json.dumps(payload).encode("utf-8"))
            finally:
                os.close(fd)
            self.held = True
            return True
        return False

    def _remove_if_stale(self):
        try:
            modified = os.path.getmtime(self.path)
        except FileNotFoundError:
            return True
        except OSError:
            return False
        if time.time() - modified <= self.stale_after:
            return False
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass
        except OSError:
            return False
        return True

    def release(self):
        if self.held:
            self.held = False
            try:
                os.remove(self.path)
            except OSError:
                pass

    def __enter__(self):
        if not self.acquire(DEFAULT_WAIT_SECONDS):
            raise FSError(f"Resource '{self.resource}' is busy. Please retry later.")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
