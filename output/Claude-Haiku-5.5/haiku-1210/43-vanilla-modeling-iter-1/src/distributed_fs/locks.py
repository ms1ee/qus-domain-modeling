"""Inter-process file locks implemented with exclusive lock files in temp/.

Lock files are created with O_CREAT | O_EXCL, which is atomic on Windows,
Linux and macOS. A lock whose file is older than the operation timeout is
considered abandoned and is removed automatically.
"""

import os
import re
import time

from distributed_fs.settings import OPERATION_TIMEOUT, TEMP_DIR

_POLL_INTERVAL = 0.05


class FileLock:
    """Named cross-process lock stored as temp/lock_<resource>.lock."""

    def __init__(self, resource, timeout=OPERATION_TIMEOUT):
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", resource)
        self.path = os.path.join(TEMP_DIR, f"lock_{safe}.lock")
        self.timeout = timeout
        self._fd = None

    def acquire(self, blocking=True):
        """Acquire the lock. Returns True on success, False otherwise."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.time() + self.timeout
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale() and self._remove_quietly():
                    continue
                if not blocking or time.time() >= deadline:
                    return False
                time.sleep(_POLL_INTERVAL)
                continue
            try:
                os.write(fd, f"{os.getpid()} {time.time()}".encode("utf-8"))
            finally:
                self._fd = fd
            return True

    def release(self):
        """Release the lock if held by this object."""
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None
            self._remove_quietly()

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _remove_quietly(self):
        try:
            os.remove(self.path)
            return True
        except OSError:
            return False


def release_locks_of_pid(pid):
    """Remove every lock file in temp/ that was created by the given process."""
    try:
        names = os.listdir(TEMP_DIR)
    except OSError:
        return
    for name in names:
        if not (name.startswith("lock_") and name.endswith(".lock")):
            continue
        path = os.path.join(TEMP_DIR, name)
        try:
            with open(path, "r", encoding="utf-8") as fh:
                owner = fh.read().split()[0]
        except (OSError, IndexError):
            continue
        if owner == str(pid):
            try:
                os.remove(path)
            except OSError:
                pass
