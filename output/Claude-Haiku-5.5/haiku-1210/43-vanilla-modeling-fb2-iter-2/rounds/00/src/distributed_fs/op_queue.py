"""Operation queue files in temp/ (queue_<file_id>.json)."""
import datetime
import os
import re
import uuid

from distributed_fs.fileutil import read_json, write_json
from distributed_fs.locking import FileLock
from distributed_fs.paths import TEMP_DIR

MAX_QUEUE_ENTRIES = 100


def queue_file_path(file_id):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", file_id)
    return os.path.join(TEMP_DIR, f"queue_{safe}.json")


class OperationQueue:
    def __init__(self, timeout_seconds):
        self.timeout = float(timeout_seconds)

    def _lock(self, file_id, owner):
        return FileLock(
            f"queue_{file_id}",
            owner=owner,
            timeout=self.timeout,
            stale_after=self.timeout,
            busy_message="Operation queue is busy, please retry later.",
        )

    def enqueue(self, file_id, client_id, operation_type):
        entry = {
            "entry_id": uuid.uuid4().hex,
            "client_id": client_id,
            "request_timestamp": datetime.datetime.now().isoformat(timespec="milliseconds"),
            "operation_type": operation_type,
            "status": "pending",
        }
        path = queue_file_path(file_id)
        with self._lock(file_id, client_id):
            entries = read_json(path, [])
            if not isinstance(entries, list):
                entries = []
            entries.append(entry)
            entries = entries[-MAX_QUEUE_ENTRIES:]
            write_json(path, entries)
        return entry

    def complete(self, file_id, entry_id, status="completed"):
        path = queue_file_path(file_id)
        with self._lock(file_id, "queue"):
            entries = read_json(path, [])
            if not isinstance(entries, list):
                return
            for entry in entries:
                if isinstance(entry, dict) and entry.get("entry_id") == entry_id:
                    entry["status"] = status
            write_json(path, entries)
