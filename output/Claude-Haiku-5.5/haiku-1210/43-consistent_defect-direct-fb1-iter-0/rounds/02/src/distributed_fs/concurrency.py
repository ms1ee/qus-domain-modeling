"""Resource locks and per-file operation queue records."""

import os
import time
from contextlib import contextmanager

from distributed_fs.config import QUEUE_LOCK_FILE, TEMP_DIR, read_json, write_json
from distributed_fs.filelock import FileLock


def current_client_id():
    """Client identifier derived from the process ID."""
    return f"client_{os.getpid()}"


def resource_lock(identifier, shared=False, blocking=True, timeout=60.0):
    """Return a FileLock for a file identifier, stored in temp/."""
    return FileLock(
        os.path.join(TEMP_DIR, f"{identifier}.lock"),
        shared=shared,
        timeout=timeout,
        blocking=blocking,
    )


class OperationQueue:
    """Records operations in temp/queue_<identifier>.queue. Files remain after completion."""

    def __init__(self, timeout=60.0):
        self.lock = FileLock(QUEUE_LOCK_FILE, timeout=timeout)

    @staticmethod
    def queue_path(identifier):
        return os.path.join(TEMP_DIR, f"queue_{identifier}.queue")

    def _update(self, identifier, mutate):
        with self.lock:
            path = self.queue_path(identifier)
            data = read_json(path, {"entries": []})
            mutate(data.setdefault("entries", []))
            write_json(path, data)

    @contextmanager
    def operation(self, identifier, client_id, operation):
        entry_id = f"{time.time_ns()}-{client_id}-{operation}"
        status = {"value": "completed"}

        def add(entries):
            entries.append({
                "entry_id": entry_id,
                "client_id": client_id,
                "timestamp": time.time(),
                "operation": operation,
                "status": "running",
            })

        def finish(entries):
            for entry in entries:
                if entry.get("entry_id") == entry_id:
                    entry["status"] = status["value"]
                    entry["finished"] = time.time()

        self._update(identifier, add)
        try:
            yield
        except BaseException:
            status["value"] = "failed"
            raise
        finally:
            self._update(identifier, finish)
