"""File locks (lock files with timeout) and operation queue files."""

import json
import os
import time

from distributed_fs.common import (BUSY_MESSAGE, OPERATION_TIMEOUT, TEMP_DIR, FSError,
                                   now_str, read_json, write_json)

QUEUE_HISTORY_LIMIT = 50


def _safe_name(name):
    return "".join(c if (c.isalnum() or c in "-._") else "_" for c in str(name))


class FileLock:
    """Exclusive lock implemented with O_CREAT|O_EXCL lock files in temp/.

    A lock older than `timeout` seconds is considered abandoned and is released
    automatically so that a crashed or stuck process cannot block others.
    """

    def __init__(self, resource, owner="system", timeout=OPERATION_TIMEOUT, wait=0.0):
        self.resource = resource
        self.owner = owner
        self.timeout = timeout
        self.wait = wait
        self.path = os.path.join(TEMP_DIR, "lock_{}.lock".format(_safe_name(resource)))
        self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _try_remove(self):
        try:
            os.remove(self.path)
            return True
        except OSError:
            return False

    def acquire(self):
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.time() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale() and self._try_remove():
                    continue
                if time.time() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"owner": self.owner, "pid": os.getpid(),
                           "resource": self.resource, "timestamp": now_str()}, fh)
            self._held = True
            return True

    def release(self):
        if self._held:
            self._try_remove()
            self._held = False

    def __enter__(self):
        if not self.acquire():
            raise FSError(BUSY_MESSAGE)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


def queue_path(file_key):
    return os.path.join(TEMP_DIR, "queue_{}".format(_safe_name(file_key)))


def _read_queue(path):
    data = read_json(path, [])
    return data if isinstance(data, list) else []


def enqueue_operation(file_key, client_id, operation):
    """Record a pending operation in temp/queue_<file>. Returns the request timestamp."""
    timestamp = time.time()
    entry = {
        "client_id": str(client_id),
        "timestamp": timestamp,
        "requested_at": now_str(),
        "operation": operation,
        "status": "PENDING",
    }
    path = queue_path(file_key)
    entries = _read_queue(path)
    entries.append(entry)
    write_json(path, entries[-QUEUE_HISTORY_LIMIT:])
    return timestamp


def complete_operation(file_key, timestamp, client_id, status):
    """Mark a queued operation as finished. The queue file is kept in temp/."""
    path = queue_path(file_key)
    entries = _read_queue(path)
    for entry in entries:
        if entry.get("timestamp") == timestamp and entry.get("client_id") == str(client_id):
            entry["status"] = status
            entry["completed_at"] = now_str()
    write_json(path, entries)
