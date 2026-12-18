"""File locks (lock files in temp/) and the operation queue records."""

import hashlib
import json
import os
import time
import uuid

from distributed_fs import config
from distributed_fs.errors import FSError

DEFAULT_BUSY_MESSAGE = "File is being written by another process. Please retry later."


def _lock_file_name(resource):
    safe = "".join(c if (c.isalnum() or c in "-_") else "_" for c in resource)[:80]
    digest = hashlib.sha1(resource.encode("utf-8")).hexdigest()[:10]
    return "{}_{}.lock".format(safe, digest)


class FileLock:
    """Exclusive lock identified by a resource name.

    The lock is a file created with O_EXCL in temp/. A lock older than the
    operation timeout is considered abandoned and is removed automatically.
    ``wait`` is the number of seconds to keep retrying (0 = single attempt).
    """

    def __init__(self, resource, timeout=30.0, wait=0.0, busy_message=DEFAULT_BUSY_MESSAGE):
        self.resource = resource
        self.timeout = float(timeout)
        self.wait = float(wait)
        self.busy_message = busy_message
        self.path = os.path.join(config.TEMP_DIR, _lock_file_name(resource))
        self._held = False

    def _expired(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _remove(self):
        try:
            os.remove(self.path)
            return True
        except OSError:
            return False

    def acquire(self):
        os.makedirs(config.TEMP_DIR, exist_ok=True)
        deadline = time.time() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                break
            except FileExistsError:
                if self._expired() and self._remove():
                    continue
                if time.time() >= deadline:
                    return False
                time.sleep(0.05)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "resource": self.resource,
                    "pid": os.getpid(),
                    "created": time.time(),
                },
                handle,
            )
        self._held = True
        return True

    def release(self):
        if self._held:
            self._remove()
            self._held = False

    def __enter__(self):
        if not self.acquire():
            raise FSError(self.busy_message)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


class OperationQueue:
    """Operation queue files in temp/; they remain after completion."""

    def submit(self, client_id, operation, target):
        os.makedirs(config.TEMP_DIR, exist_ok=True)
        now = time.time()
        path = os.path.join(
            config.TEMP_DIR,
            "queue_{}_{}_{}.json".format(time.time_ns(), client_id, uuid.uuid4().hex[:8]),
        )
        record = {
            "client_id": client_id,
            "timestamp": now,
            "operation": operation,
            "target": target,
            "status": "pending",
        }
        config.write_json(path, record)
        return path

    def complete(self, path, status):
        record = config.read_json(path, {})
        record["status"] = status
        record["completed"] = time.time()
        config.write_json(path, record)
