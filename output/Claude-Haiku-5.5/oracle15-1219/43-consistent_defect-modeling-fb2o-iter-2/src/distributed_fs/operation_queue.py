"""Operation queue files (temp/queue_<file_id>.json). Files remain after operations finish."""
import time

from distributed_fs.filelock import FileLock
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import lock_path, queue_path

MAX_ENTRIES = 100


class OperationQueue:
    def __init__(self, timeout, stale_timeout):
        self.timeout = float(timeout)
        self.stale_timeout = float(stale_timeout)

    def _lock(self, file_id):
        return FileLock(lock_path(f"queue_{file_id}"), timeout=self.timeout, stale_timeout=self.stale_timeout)

    def enqueue(self, file_id, client_id, operation):
        """Record a pending operation. Returns the entry, or None if the queue is busy."""
        entry = {
            "client_id": client_id,
            "request_timestamp": time.time(),
            "operation": operation,
            "status": "pending",
        }
        lock = self._lock(file_id)
        if not lock.acquire():
            return None
        try:
            path = queue_path(file_id)
            data = read_json(path, {"file_id": file_id, "entries": []})
            entries = list(data.get("entries", []))
            entries.append(entry)
            write_json(path, {"file_id": file_id, "entries": entries[-MAX_ENTRIES:]})
        finally:
            lock.release()
        return entry

    def complete(self, file_id, entry, status):
        if entry is None:
            return
        lock = self._lock(file_id)
        if not lock.acquire():
            return
        try:
            path = queue_path(file_id)
            data = read_json(path, {"file_id": file_id, "entries": []})
            entries = data.get("entries", [])
            for item in entries:
                if (
                    item.get("request_timestamp") == entry["request_timestamp"]
                    and item.get("client_id") == entry["client_id"]
                ):
                    item["status"] = status
                    break
            write_json(path, {"file_id": file_id, "entries": entries})
        finally:
            lock.release()
