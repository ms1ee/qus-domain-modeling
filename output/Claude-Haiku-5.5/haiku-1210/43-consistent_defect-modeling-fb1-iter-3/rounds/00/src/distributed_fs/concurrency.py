"""File locks and operation queue files stored in temp/."""
import json
import os
import threading
import time

from distributed_fs.errors import DFSError
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import TEMP_DIR, ensure_base_dirs

BUSY_MESSAGE = "File is being written by another process, please retry later."
QUEUE_LIMIT = 100
_queue_guard = threading.Lock()


def safe_name(name):
    """Turn an arbitrary resource name into a safe file name fragment."""
    return "".join(c if (c.isalnum() or c in "-._") else "_" for c in name)


class FileLock:
    """Exclusive, non-blocking lock implemented with O_CREAT|O_EXCL lock files.

    A lock whose file is older than the timeout is considered abandoned
    (e.g. the holder crashed) and is automatically released.
    """

    def __init__(self, resource, holder="unknown", timeout=60):
        self.resource = resource
        self.holder = holder
        self.timeout = timeout
        self.path = os.path.join(TEMP_DIR, f"{safe_name(resource)}.lock")
        self.acquired = False

    def acquire(self):
        """Try to acquire the lock once. Returns True on success."""
        ensure_base_dirs()
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._expired():
                    self._force_remove()
                    continue
                return False
            except OSError:
                return False
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(json.dumps({
                    "holder": str(self.holder),
                    "acquired_at": time.time(),
                    "timeout": self.timeout,
                }))
            self.acquired = True
            return True
        return False

    def _expired(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _force_remove(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def release(self):
        if self.acquired:
            self._force_remove()
            self.acquired = False

    def __enter__(self):
        if not self.acquire():
            raise DFSError(BUSY_MESSAGE)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


def queue_path(identifier):
    return os.path.join(TEMP_DIR, f"queue_{safe_name(identifier)}.json")


def enqueue_operation(identifier, client_id, operation_type):
    """Record a request in the operation queue file of the target file.

    Queue files remain in temp/ after the operation completes.
    """
    ensure_base_dirs()
    with _queue_guard:
        path = queue_path(identifier)
        entries = read_json(path, [])
        if not isinstance(entries, list):
            entries = []
        entries.append({
            "client_id": str(client_id),
            "request_timestamp": time.time(),
            "operation_type": operation_type,
        })
        write_json(path, entries[-QUEUE_LIMIT:])
