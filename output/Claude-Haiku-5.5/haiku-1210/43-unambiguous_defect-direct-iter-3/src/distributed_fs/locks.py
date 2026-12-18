"""Inter-process exclusive locks.

A lock is created atomically with O_CREAT | O_EXCL inside temp/, which works
identically on Windows, Linux and macOS. The lock file records the owner PID.
Locks older than the operation timeout are considered abandoned and removed.
"""

import hashlib
import json
import os
import time

from distributed_fs.errors import LockBusy
from distributed_fs.paths import TEMP_DIR


class FileLock:
    """Exclusive lock identified by a resource name.

    wait=False: fail immediately with LockBusy if the lock is held.
    wait=True:  retry until ``timeout`` seconds have elapsed.
    """

    def __init__(self, resource, timeout=30.0, wait=False, busy_message=None):
        digest = hashlib.sha1(resource.encode("utf-8")).hexdigest()
        self.path = os.path.join(TEMP_DIR, f"lock_{digest}.lock")
        self.resource = resource
        self.timeout = float(timeout)
        self.wait = wait
        self.busy_message = busy_message or f"Resource '{resource}' is busy, please retry later."
        self._held = False

    def acquire(self):
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + (self.timeout if self.wait else 0.0)
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                self._break_if_stale()
            else:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    json.dump(
                        {"pid": os.getpid(), "resource": self.resource, "time": time.time()},
                        fh,
                    )
                self._held = True
                return self
            if time.monotonic() >= deadline:
                raise LockBusy(self.busy_message)
            time.sleep(0.05)

    def _break_if_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return
        if age > self.timeout:
            try:
                os.remove(self.path)
            except OSError:
                pass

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
