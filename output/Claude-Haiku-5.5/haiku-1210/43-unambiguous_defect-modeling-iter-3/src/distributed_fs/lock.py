"""Cross-platform file locking based on exclusive lock files.

A lock is held while its lock file exists. Lock files older than the
operation timeout are considered abandoned and are removed automatically.
"""
import json
import os
import re
import time
from contextlib import contextmanager

from distributed_fs import paths
from distributed_fs.errors import FileBusy


def lock_path_for(resource_name):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", resource_name)
    return paths.temp_file(f"lock_{safe}.lock")


class FileLock:
    """Lock identified by a resource name, stored as a file under temp/."""

    def __init__(self, resource_name, timeout_seconds=30):
        self.resource_name = resource_name
        self.timeout_seconds = max(1, int(timeout_seconds))
        self.lock_file_path = lock_path_for(resource_name)
        self.acquired = False
        self.acquired_time = None

    def _break_if_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.lock_file_path)
        except OSError:
            return
        if age > self.timeout_seconds:
            try:
                os.remove(self.lock_file_path)
            except OSError:
                pass

    def acquire(self, wait_seconds=0.0, poll_interval=0.05):
        """Try to acquire the lock, waiting up to ``wait_seconds``."""
        os.makedirs(paths.TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + max(0.0, float(wait_seconds))
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
        while True:
            try:
                fd = os.open(self.lock_file_path, flags, 0o644)
            except FileExistsError:
                self._break_if_stale()
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                time.sleep(min(poll_interval, remaining))
                continue
            now = time.time()
            payload = {
                "resource": self.resource_name,
                "acquired": now,
                "timeout": self.timeout_seconds,
                "pid": os.getpid(),
            }
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            self.acquired = True
            self.acquired_time = now
            return True

    def release(self):
        if not self.acquired:
            return
        try:
            os.remove(self.lock_file_path)
        except OSError:
            pass
        self.acquired = False
        self.acquired_time = None


@contextmanager
def acquire_lock(resource_name, timeout_seconds=30, wait_seconds=0.0, busy_message=None):
    """Context manager holding a FileLock; raises FileBusy if not acquired."""
    lock = FileLock(resource_name, timeout_seconds)
    if not lock.acquire(wait_seconds):
        raise FileBusy(busy_message)
    try:
        yield lock
    finally:
        lock.release()
