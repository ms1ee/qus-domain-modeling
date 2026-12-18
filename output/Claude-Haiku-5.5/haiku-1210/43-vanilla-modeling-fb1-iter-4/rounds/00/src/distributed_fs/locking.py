"""Lock-file based inter-process locking with a stale-lock timeout.

A lock is a file created with O_CREAT | O_EXCL in temp/. If a lock file is
older than the timeout, it is assumed to belong to a stalled process and is
removed automatically.
"""
import json
import os
import time

from distributed_fs.errors import FsError
from distributed_fs.paths import TEMP_DIR

DEFAULT_LOCK_TIMEOUT = 30


class LockBusyError(FsError):
    """Raised when a lock cannot be acquired."""


def sanitize_name(name):
    """Turn an arbitrary name into a safe file-name fragment."""
    return "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in str(name))


class FileLock:
    """Inter-process lock identified by a resource name."""

    def __init__(self, resource, owner="unknown", timeout=DEFAULT_LOCK_TIMEOUT):
        self.resource = resource
        self.owner = owner
        self.timeout = timeout
        self.path = os.path.join(TEMP_DIR, "lock_%s.lock" % sanitize_name(resource))
        self.held = False

    def try_acquire(self):
        """Try once to acquire the lock. Returns True on success."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        for _attempt in range(2):
            try:
                descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._remove_if_stale():
                    return False
                continue
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump({
                    "resource": self.resource,
                    "owner": self.owner,
                    "pid": os.getpid(),
                    "acquired_at": time.time(),
                }, handle)
            self.held = True
            return True
        return False

    def _remove_if_stale(self):
        """Remove the lock file if it exceeded the timeout. Returns True if the lock may be retried."""
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return True
        if age <= self.timeout:
            return False
        try:
            os.remove(self.path)
        except FileNotFoundError:
            return True
        except OSError:
            return False
        return True

    def acquire(self, wait_seconds=0.0, poll_interval=0.05):
        """Acquire the lock, waiting up to wait_seconds. Returns True on success."""
        deadline = time.monotonic() + wait_seconds
        while True:
            if self.try_acquire():
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(poll_interval)

    def release(self):
        """Release the lock if held."""
        if self.held:
            try:
                os.remove(self.path)
            except OSError:
                pass
            self.held = False

    def __enter__(self):
        if not self.acquire():
            raise LockBusyError("Resource '%s' is busy. Please retry later." % self.resource)
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.release()
        return False
