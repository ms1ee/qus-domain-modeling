"""File locks and operation queue files stored in temp/."""

import os
import re
import time

from distributed_fs.config import read_json, write_json
from distributed_fs.errors import FSError
from distributed_fs.paths import TEMP_DIR

BUSY_MESSAGE = "File is being written by another process, please retry later."
_POLL_INTERVAL = 0.05


def safe_name(name):
    """Turn an arbitrary resource name into a safe file name fragment."""
    return re.sub(r"[^A-Za-z0-9_.-]", "_", name)


class FileLock:
    """Cross-process lock based on exclusive creation of a lock file.

    Lock files older than stale_after seconds are considered abandoned
    (operation timeout) and are removed automatically.
    """

    def __init__(self, name, timeout=0.0, stale_after=30.0):
        self.path = os.path.join(TEMP_DIR, safe_name(name) + ".lock")
        self.timeout = float(timeout)
        self.stale_after = float(stale_after)
        self._fd = None

    def acquire(self):
        """Try to acquire the lock, waiting up to timeout seconds."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                self._break_if_stale()
                if time.monotonic() >= deadline:
                    return False
                time.sleep(_POLL_INTERVAL)
                continue
            os.write(fd, str(os.getpid()).encode("ascii"))
            self._fd = fd
            return True

    def _break_if_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return
        if age > self.stale_after:
            try:
                os.remove(self.path)
            except OSError:
                pass

    def release(self):
        if self._fd is None:
            return
        try:
            os.close(self._fd)
        finally:
            self._fd = None
        try:
            os.remove(self.path)
        except OSError:
            pass

    def __enter__(self):
        if not self.acquire():
            raise FSError(BUSY_MESSAGE)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


def queue_path(key):
    return os.path.join(TEMP_DIR, f"queue_{safe_name(key)}.json")


def enqueue_operation(key, client_id, operation):
    """Record a request in the operation queue file queue_<filename>.json.

    Returns the request timestamp, which identifies the entry.
    """
    entry = {
        "client_id": client_id,
        "timestamp": time.time(),
        "operation": operation,
        "status": "pending",
    }
    with FileLock(f"queue_{key}", timeout=5.0, stale_after=30.0):
        path = queue_path(key)
        entries = read_json(path, [])
        if not isinstance(entries, list):
            entries = []
        entries.append(entry)
        write_json(path, entries[-100:])
    return entry["timestamp"]


def complete_operation(key, timestamp, status):
    """Mark a previously enqueued request as finished."""
    with FileLock(f"queue_{key}", timeout=5.0, stale_after=30.0):
        path = queue_path(key)
        entries = read_json(path, [])
        if not isinstance(entries, list):
            return
        for entry in entries:
            if isinstance(entry, dict) and entry.get("timestamp") == timestamp:
                entry["status"] = status
        write_json(path, entries)
