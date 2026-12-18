"""File-based lock used for inter-process synchronization.

A lock is represented by an exclusively created lock file in temp/locks/.
Locks older than the operation timeout are considered abandoned and released.
"""

import json
import os
import time

from distributed_fs.config import LOCKS_DIR, OPERATION_TIMEOUT


class FileLock:
    def __init__(self, resource, owner, timeout=OPERATION_TIMEOUT):
        safe = "".join(c if (c.isalnum() or c in "-_.") else "_" for c in resource)
        self.path = os.path.join(LOCKS_DIR, safe + ".lock")
        self.resource = resource
        self.owner = owner
        self.timeout = timeout
        self.held = False

    def _break_if_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except FileNotFoundError:
            return True
        if age > self.timeout:
            try:
                os.remove(self.path)
            except FileNotFoundError:
                pass
            return True
        return False

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to `wait` seconds. Returns bool."""
        os.makedirs(LOCKS_DIR, exist_ok=True)
        deadline = time.time() + wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._break_if_stale():
                    continue
                if time.time() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"owner": self.owner, "resource": self.resource,
                           "acquired": time.time()}, f)
            self.held = True
            return True

    def release(self):
        if self.held:
            self.held = False
            try:
                os.remove(self.path)
            except FileNotFoundError:
                pass
