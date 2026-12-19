"""Lock files stored in temp/ for inter-process synchronization.

A lock is an exclusively created file. A lock older than the operation
timeout is considered abandoned and is released automatically.
"""

import os
import re
import time

from distributed_fs.paths import OPERATION_TIMEOUT, TEMP_DIR, ensure_dir


class ResourceLock:
    def __init__(self, resource, timeout=OPERATION_TIMEOUT):
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", resource)
        self.resource = resource
        self.timeout = timeout
        self.path = os.path.join(TEMP_DIR, f"{safe_name}.lock")
        self._fd = None

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to *wait* seconds. Returns bool."""
        ensure_dir(TEMP_DIR)
        deadline = time.time() + max(0.0, wait)
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale() and self._remove():
                    continue
                if time.time() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            os.write(fd, f"{os.getpid()} {time.time():.6f}\n".encode("ascii"))
            self._fd = fd
            return True

    def release(self):
        if self._fd is None:
            return
        try:
            os.close(self._fd)
        except OSError:
            pass
        self._fd = None
        self._remove()

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _remove(self):
        try:
            os.remove(self.path)
            return True
        except FileNotFoundError:
            return True
        except OSError:
            return False
