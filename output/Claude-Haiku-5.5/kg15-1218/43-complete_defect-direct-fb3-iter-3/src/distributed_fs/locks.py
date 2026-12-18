"""File locks, waiting helpers and operation queue files."""

import contextlib
import json
import os
import time
import uuid

from distributed_fs.config import TEMP_DIR, write_json
from distributed_fs.errors import FSError

BUSY_MESSAGE = "File is being written by another process. Please retry later."


class FileLock:
    """Exclusive lock implemented with an O_EXCL lock file in temp/.

    A lock older than the operation timeout is considered abandoned and is released.
    """

    def __init__(self, resource, timeout=30.0):
        safe = "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in resource)
        self.path = os.path.join(TEMP_DIR, safe + ".lock")
        self.timeout = float(timeout)
        self.held = False

    def _try_create(self):
        os.makedirs(TEMP_DIR, exist_ok=True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"pid": os.getpid(), "created": time.time()}, fh)
        return True

    def acquire(self):
        for _ in range(2):
            if self._try_create():
                self.held = True
                return True
            try:
                age = time.time() - os.path.getmtime(self.path)
            except OSError:
                continue
            if age <= self.timeout:
                return False
            # The holder exceeded the operation timeout: release the stale lock.
            try:
                os.remove(self.path)
            except OSError:
                pass
        return False

    def release(self):
        if self.held:
            self.held = False
            try:
                os.remove(self.path)
            except OSError:
                pass


@contextlib.contextmanager
def locked(resource, timeout=30.0, wait=0.0, message=BUSY_MESSAGE):
    """Hold an exclusive lock on resource, waiting up to `wait` seconds."""
    lock = FileLock(resource, timeout)
    deadline = time.time() + wait
    while not lock.acquire():
        if time.time() >= deadline:
            raise FSError(message)
        time.sleep(0.05)
    try:
        yield lock
    finally:
        lock.release()


@contextlib.contextmanager
def operation_queue(client_id, operation, target):
    """Record an operation in a queue file in temp/.

    The file records client ID, request timestamp, operation type and target. It is
    kept in temp/ after the operation completes, with its status updated.
    """
    record = {
        "client_id": client_id,
        "request_timestamp": time.time(),
        "operation": operation,
        "target": target,
        "status": "pending",
    }
    name = f"queue_{time.time_ns()}_client{client_id}_{uuid.uuid4().hex[:8]}.json"
    path = os.path.join(TEMP_DIR, name)
    write_json(path, record)
    try:
        yield path
    except BaseException:
        record["status"] = "failed"
        write_json(path, record)
        raise
    record["status"] = "completed"
    write_json(path, record)
