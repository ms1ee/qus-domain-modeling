"""Per-file operation queue records stored in temp/queue_<filename>.json."""
import os
import time
import uuid

from distributed_fs.config import TEMP_DIR, read_json, write_json_atomic
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock, safe_name


class OperationQueue:
    """Records operations on one resource. Entries remain after completion."""

    def __init__(self, resource, timeout=30.0):
        self.resource = resource
        self.timeout = float(timeout)
        self.path = os.path.join(TEMP_DIR, f"queue_{safe_name(resource)}.json")
        self._lock_resource = f"queue_{safe_name(resource)}"

    def _update(self, mutate):
        lock = FileLock(self._lock_resource, timeout=self.timeout, wait=5.0)
        if not lock.acquire():
            raise FSError("Operation queue is busy. Please retry later.")
        try:
            entries = read_json(self.path, [])
            if not isinstance(entries, list):
                entries = []
            result = mutate(entries)
            write_json_atomic(self.path, entries)
            return result
        finally:
            lock.release()

    def enqueue(self, client_id, operation):
        """Append a 'running' entry and return its id."""
        entry_id = uuid.uuid4().hex

        def add(entries):
            entries.append({
                "id": entry_id,
                "client_id": client_id,
                "timestamp": time.time(),
                "operation": operation,
                "status": "running",
            })

        self._update(add)
        return entry_id

    def complete(self, entry_id, status):
        """Mark an entry as done or failed. Never raises for queue contention."""

        def mark(entries):
            for entry in entries:
                if entry.get("id") == entry_id:
                    entry["status"] = status
                    entry["completed"] = time.time()
                    break

        try:
            self._update(mark)
        except FSError:
            pass
