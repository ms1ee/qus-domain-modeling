"""Inter-process locking and operation queue files.

Locks are implemented with exclusive lock files (os.O_CREAT | os.O_EXCL), which work on
Windows, Linux and macOS using only the standard library. Lock files older than the
operation timeout are considered stale and are removed automatically.
"""
import json
import os
import re
import time
import uuid

from distributed_fs.errors import FSError
from distributed_fs.settings import LOCK_DIR, TEMP_DIR, read_json, write_json_atomic

_UNSAFE_CHARS = re.compile(r"[^A-Za-z0-9_.-]")


class FileLock:
    """Exclusive, named, inter-process lock usable as a context manager."""

    def __init__(self, resource, stale_after=30.0, wait=0.0, error_message=None):
        self.resource = resource
        self.path = os.path.join(LOCK_DIR, _UNSAFE_CHARS.sub("_", resource) + ".lock")
        self.stale_after = float(stale_after)
        self.wait = float(wait)
        self.error_message = error_message or "Resource '{}' is locked by another process.".format(resource)
        self.token = uuid.uuid4().hex
        self.held = False

    def _is_expired(self):
        try:
            return time.time() - os.path.getmtime(self.path) > self.stale_after
        except OSError:
            return False

    def _remove_file(self):
        try:
            os.remove(self.path)
            return True
        except OSError:
            return False

    def acquire(self):
        """Try to acquire the lock, waiting up to self.wait seconds. Returns True on success."""
        os.makedirs(LOCK_DIR, exist_ok=True)
        deadline = time.monotonic() + self.wait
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
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({
                    "token": self.token,
                    "pid": os.getpid(),
                    "resource": self.resource,
                    "acquired": time.time(),
                }, handle)
            self.held = True
            return True

    def release(self):
        """Release the lock if this object holds it."""
        if not self.held:
            return
        self.held = False
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                info = json.load(handle)
        except (OSError, ValueError):
            info = {}
        if info.get("token") == self.token:
            self._remove_file()

    def __enter__(self):
        if not self.acquire():
            raise FSError(self.error_message)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


class OperationQueue:
    """Operation queue records stored as JSON files in temp/.

    Records are kept after the operation completes, with their final status.
    """

    @staticmethod
    def record(client_id, op_type, target):
        timestamp = time.time()
        name = "queue_{}_client{}_{}_{}.json".format(
            int(timestamp * 1000), client_id, op_type, uuid.uuid4().hex[:6]
        )
        path = os.path.join(TEMP_DIR, name)
        write_json_atomic(path, {
            "client_id": client_id,
            "timestamp": timestamp,
            "operation": op_type,
            "target": target,
            "status": "pending",
        })
        return path

    @staticmethod
    def update(path, status):
        data = read_json(path, None)
        if not isinstance(data, dict):
            return
        data["status"] = status
        data["finished"] = time.time()
        write_json_atomic(path, data)
