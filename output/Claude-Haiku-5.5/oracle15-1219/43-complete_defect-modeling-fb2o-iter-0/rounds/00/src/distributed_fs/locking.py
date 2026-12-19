"""Concurrency control: resource lock files and operation queue files."""

import json
import os
import re
import time
import uuid

from distributed_fs.config import read_json, write_json
from distributed_fs.errors import FSError
from distributed_fs.paths import LOCKS_DIR, TEMP_DIR

BUSY_MESSAGE = "File is being written by another process, please retry later."


def safe_name(text):
    """Turn an arbitrary resource name into a safe file name fragment."""
    return re.sub(r"[^A-Za-z0-9_.-]", "_", str(text))


class ResourceLock:
    """Inter-process lock identified by a resource name.

    The lock is a file created exclusively in temp/locks/. A lock whose file
    is older than the operation timeout is considered abandoned and removed.
    """

    def __init__(self, resource, timeout=30, busy_message=BUSY_MESSAGE, wait=0.0):
        os.makedirs(LOCKS_DIR, exist_ok=True)
        self.resource = resource
        self.timeout = int(timeout)
        self.busy_message = busy_message
        self.wait = float(wait)
        self.path = os.path.join(LOCKS_DIR, safe_name(resource) + ".lock")
        self._held = False

    def acquire(self):
        deadline = time.monotonic() + self.wait
        while True:
            if self._try_create():
                return True
            if self._remove_if_stale():
                continue
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)

    def _try_create(self):
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "pid": os.getpid(),
                    "resource": self.resource,
                    "acquired": time.time(),
                    "timeout": self.timeout,
                },
                handle,
            )
        self._held = True
        return True

    def _remove_if_stale(self):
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

    def release(self):
        if self._held:
            try:
                os.remove(self.path)
            except FileNotFoundError:
                pass
            self._held = False

    def __enter__(self):
        if not self.acquire():
            raise FSError(self.busy_message)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


class OperationQueue:
    """Operation queue records stored as temporary files in temp/.

    Files remain in temp/ after the operation completes; their status field
    is updated to reflect the outcome.
    """

    @staticmethod
    def record(client_id, user_id, operation, target):
        os.makedirs(TEMP_DIR, exist_ok=True)
        now = time.time()
        token = uuid.uuid4().hex[:8]
        name = f"queue_{int(now * 1000000)}_{safe_name(client_id)}_{token}.json"
        path = os.path.join(TEMP_DIR, name)
        write_json(path, {
            "client_id": client_id,
            "request_timestamp": now,
            "request_time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)),
            "user": user_id,
            "operation": operation,
            "target": target,
            "status": "queued",
        })
        return path

    @staticmethod
    def complete(path, status):
        data = read_json(path, None)
        if isinstance(data, dict):
            data["status"] = status
            data["completed_time"] = time.strftime("%Y-%m-%d %H:%M:%S")
            write_json(path, data)
