"""Lock files used for inter-process synchronisation.

A lock is represented by an exclusively created file in temp/. Locks older
than the operation timeout are considered abandoned and are broken automatically.
"""

import json
import os
import re
import time

from distributed_fs.config import TEMP_DIR, load_system_config


class FileLock:
    """Cross-process lock identified by a resource name."""

    POLL_INTERVAL = 0.05

    def __init__(self, name, timeout=None):
        if timeout is None:
            timeout = load_system_config().get("operation_timeout", 30)
        self.timeout = float(timeout)
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", name)
        self.path = os.path.join(TEMP_DIR, safe_name + ".lock")
        self._held = False

    def _try_create(self):
        os.makedirs(TEMP_DIR, exist_ok=True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"pid": os.getpid(), "acquired": time.time()}, handle)
        return True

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

    def acquire(self, blocking=True):
        """Acquire the lock. Returns True on success, False otherwise."""
        if self._held:
            return True
        deadline = time.time() + self.timeout
        while True:
            if self._try_create():
                self._held = True
                return True
            self._break_if_stale()
            if not blocking:
                if self._try_create():
                    self._held = True
                    return True
                return False
            if time.time() >= deadline:
                return False
            time.sleep(self.POLL_INTERVAL)

    def release(self):
        """Release the lock if held by this object."""
        if self._held:
            self._held = False
            try:
                os.remove(self.path)
            except OSError:
                pass
