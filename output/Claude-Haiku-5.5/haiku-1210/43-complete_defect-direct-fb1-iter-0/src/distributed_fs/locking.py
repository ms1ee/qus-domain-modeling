"""File locks (exclusive lock files with stale-lock timeout) and the operation queue."""
import json
import os
import time
import uuid

from .config import read_json, write_json
from .errors import FileBusyError
from .paths import LOCKS_DIR, TEMP_DIR


def _safe_name(resource):
    return "".join(ch if (ch.isalnum() or ch in "._-") else "_" for ch in str(resource))


class FileLock:
    """Exclusive inter-process lock implemented with O_CREAT | O_EXCL lock files.

    Locks older than `timeout` seconds are considered abandoned and are released
    automatically. `wait` controls how long acquire() retries before raising FileBusyError.
    """

    def __init__(self, resource, owner="system", timeout=30.0, wait=0.0, busy_message=None):
        self.resource = resource
        self.owner = owner
        self.timeout = float(timeout)
        self.wait = float(wait)
        self.busy_message = busy_message or "File is being written by another process. Please retry later."
        self.path = os.path.join(LOCKS_DIR, _safe_name(resource) + ".lock")
        self._held = False

    def _is_stale(self):
        acquired = None
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            acquired = float(data["acquired"])
        except (OSError, ValueError, KeyError, TypeError):
            try:
                acquired = os.path.getmtime(self.path)
            except OSError:
                return False
        return (time.time() - acquired) > self.timeout

    def _remove_stale(self):
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass
        except OSError:
            raise FileBusyError(self.busy_message)

    def acquire(self):
        os.makedirs(LOCKS_DIR, exist_ok=True)
        deadline = time.time() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    self._remove_stale()
                    continue
                if time.time() >= deadline:
                    raise FileBusyError(self.busy_message)
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "resource": self.resource,
                        "owner": self.owner,
                        "pid": os.getpid(),
                        "acquired": time.time(),
                    },
                    handle,
                )
            self._held = True
            return self

    def release(self):
        if self._held:
            try:
                os.remove(self.path)
            except OSError:
                pass
            self._held = False

    def __enter__(self):
        return self.acquire()

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


def enqueue_operation(client_id, operation, target):
    """Write an operation queue record into temp/. Returns the record path.

    Queue files remain in temp/ after the operation completes.
    """
    now = time.time()
    name = "queue_{}_{}_{}_{}.json".format(
        int(now * 1000), client_id, operation, uuid.uuid4().hex[:8]
    )
    path = os.path.join(TEMP_DIR, name)
    write_json(
        path,
        {
            "client_id": client_id,
            "request_timestamp": now,
            "operation": operation,
            "target": target,
            "status": "pending",
        },
    )
    return path


def complete_operation(path, status):
    """Update an operation queue record with its final status."""
    record = read_json(path, None)
    if not isinstance(record, dict):
        return
    record["status"] = status
    record["finished_timestamp"] = time.time()
    try:
        write_json(path, record)
    except OSError:
        pass
