"""JSON persistence helpers and lock-protected read-modify-write stores."""
import copy
import json
import os
import time

from distributed_fs.errors import ProxyError
from distributed_fs.file_lock import FileLock


def read_json(path, default):
    """Read a JSON document; return a copy of default if it is missing or broken."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (FileNotFoundError, json.JSONDecodeError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Write JSON atomically (temporary file followed by os.replace)."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{time.time_ns()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


class LockedJsonStore:
    """A JSON dictionary file whose updates are serialized by a file lock."""

    def __init__(self, path, lock_name, timeout, wait_seconds=5.0):
        self.path = path
        self.lock_name = lock_name
        self.timeout = timeout
        self.wait_seconds = wait_seconds

    def read(self):
        return read_json(self.path, {})

    def transact(self, func):
        """Run func(data) under the lock. The data is saved only if func does not raise."""
        lock = FileLock(self.lock_name, owner=str(os.getpid()), timeout=self.timeout)
        if not lock.acquire(wait_seconds=self.wait_seconds):
            raise ProxyError("System busy, please retry later.", 503)
        try:
            data = self.read()
            result = func(data)
            write_json(self.path, data)
            return result
        finally:
            lock.release()
