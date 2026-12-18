"""Inter-process lock files and a locked read-modify-write helper."""
import json
import os
import re
import time

from distributed_fs import paths
from distributed_fs.errors import DFSError
from distributed_fs.fileutil import read_json, write_json_atomic

_UNSAFE = re.compile(r"[^A-Za-z0-9_.\-]")


class FileLock:
    """Exclusive lock based on O_CREAT|O_EXCL lock files in temp/locks/.

    This works identically on Windows, Linux and macOS. A lock whose file is
    older than timeout_seconds is considered abandoned and is released
    automatically so that a crashed process cannot block the system forever.
    """

    def __init__(self, resource, timeout_seconds=30):
        self.resource = resource
        self.timeout_seconds = timeout_seconds
        self.path = os.path.join(paths.LOCKS_DIR, _UNSAFE.sub("_", resource) + ".lock")
        self._fd = None

    def acquire(self, wait_seconds=0.0):
        """Try to take the lock. Returns True on success, False if still busy."""
        os.makedirs(paths.LOCKS_DIR, exist_ok=True)
        deadline = time.monotonic() + max(0.0, wait_seconds)
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_expired() and self._remove_file():
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            info = {"resource": self.resource, "pid": os.getpid(),
                    "acquired_at": time.time()}
            os.write(fd, json.dumps(info).encode("utf-8"))
            self._fd = fd
            return True

    def release(self):
        if self._fd is not None:
            try:
                os.close(self._fd)
            finally:
                self._fd = None
            self._remove_file()

    def _is_expired(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout_seconds

    def _remove_file(self):
        try:
            os.remove(self.path)
            return True
        except OSError:
            return False


def locked_update_json(path, default, mutate, resource, timeout_seconds=30,
                       wait_seconds=5.0):
    """Read a JSON dict under a lock, let mutate() change it, and write it back.

    mutate(data) may raise DFSError to abort without writing. Its return value
    is returned to the caller.
    """
    lock = FileLock(resource, timeout_seconds)
    if not lock.acquire(wait_seconds):
        raise DFSError("System is busy, please retry later.")
    try:
        data = read_json(path, default)
        if not isinstance(data, dict):
            data = default
        result = mutate(data)
        write_json_atomic(path, data)
        return result
    finally:
        lock.release()
