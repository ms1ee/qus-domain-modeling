"""Lock files used for inter-process synchronization.

An exclusive lock is a lock file created atomically with O_EXCL. It records the
owner and the acquisition time, and it is removed when released. If a lock file is
older than the operation timeout it is considered stale and is removed.

A shared lock (used for reads) does not create a lock file of its own. It only
requires that no exclusive lock file exists, so any number of readers can proceed
at the same time while a writer is excluded.
"""

import json
import os
import time

from distributed_fs.errors import FSError

BUSY_MESSAGE = "File is being written by another process. Please retry later."


class LockBusyError(FSError):
    """Raised when a lock cannot be acquired."""


class FileLock:
    def __init__(self, path, owner, exclusive=True, timeout=60):
        self.path = path
        self.owner = str(owner)
        self.exclusive = bool(exclusive)
        self.timeout = float(timeout)
        self._held = False

    def _lock_is_stale(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            acquired = float(data["acquired"])
        except (OSError, ValueError, KeyError, TypeError):
            try:
                acquired = os.path.getmtime(self.path)
            except OSError:
                return False
        return time.time() - acquired > self.timeout

    def _remove_stale(self):
        try:
            os.remove(self.path)
            return True
        except FileNotFoundError:
            return True
        except OSError:
            return False

    def _try_create(self):
        try:
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError:
            return False
        try:
            payload = json.dumps({
                "owner": self.owner,
                "exclusive": True,
                "pid": os.getpid(),
                "acquired": time.time(),
            }).encode("utf-8")
            os.write(fd, payload)
        finally:
            os.close(fd)
        return True

    def acquire(self, wait=0.0):
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        deadline = time.time() + max(0.0, float(wait))
        while True:
            if self.exclusive:
                if self._try_create():
                    self._held = True
                    return self
            elif not os.path.exists(self.path):
                return self

            if os.path.exists(self.path) and self._lock_is_stale():
                if self._remove_stale():
                    continue
                raise LockBusyError(BUSY_MESSAGE)

            if time.time() >= deadline:
                raise LockBusyError(BUSY_MESSAGE)
            time.sleep(0.05)

    def release(self):
        if not self._held:
            return
        self._held = False
        try:
            os.remove(self.path)
        except OSError:
            pass

    def __enter__(self):
        return self.acquire(wait=0.0)

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
