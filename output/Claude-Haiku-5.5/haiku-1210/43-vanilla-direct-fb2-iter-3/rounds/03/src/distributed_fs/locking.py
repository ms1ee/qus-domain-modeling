"""Cross-process lock files with a stale-lock timeout.

A lock is a file created with O_EXCL inside temp/. A lock whose modification
time is older than the operation timeout is considered abandoned and is
released automatically.
"""
import os
import time
from pathlib import Path

from distributed_fs.config import TEMP_DIR
from distributed_fs.errors import FSError

DEFAULT_TIMEOUT = 30.0
BUSY_MESSAGE = "Resource is busy. Please retry later."


class FileLock:
    """Exclusive lock backed by an O_EXCL lock file."""

    def __init__(self, path, timeout=0.0, stale_after=DEFAULT_TIMEOUT,
                 busy_message=BUSY_MESSAGE, poll_interval=0.05):
        self.path = Path(path)
        self.timeout = float(timeout)
        self.stale_after = float(stale_after)
        self.busy_message = busy_message
        self.poll_interval = poll_interval
        self._held = False

    def acquire(self):
        """Try to acquire the lock; returns True on success, False when busy."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._break_if_stale():
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(self.poll_interval)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(f"{os.getpid()} {time.time():.6f}\n")
            self._held = True
            return True

    def _break_if_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except FileNotFoundError:
            return True
        except OSError:
            return False
        if age <= self.stale_after:
            return False
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass
        except OSError:
            return False
        return True

    def release(self):
        if self._held:
            self._held = False
            try:
                os.remove(self.path)
            except OSError:
                pass

    def __enter__(self):
        if not self.acquire():
            raise FSError(self.busy_message)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


def named_lock(name, timeout=5.0, busy_message=BUSY_MESSAGE, stale_after=DEFAULT_TIMEOUT):
    """Lock identified by a resource name, stored as temp/<name>.lock."""
    return FileLock(TEMP_DIR / f"{name}.lock", timeout=timeout,
                    stale_after=stale_after, busy_message=busy_message)
