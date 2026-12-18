"""Operation queue files kept in temp/queue_<file_id>.json.

Queue files remain in temp/ after an operation completes.
"""
import os
import time
import uuid

from distributed_fs.errors import FSError
from distributed_fs.file_lock import STATE_LOCK_WAIT_SECONDS, state_lock
from distributed_fs.json_store import read_json, write_json_atomic
from distributed_fs.paths import TEMP_DIR

MAX_QUEUE_ENTRIES = 50


def _stamp():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class OperationQueue:
    def __init__(self, timeout):
        self.timeout = timeout

    def queue_path(self, file_id):
        return os.path.join(TEMP_DIR, f"queue_{file_id}.json")

    def enqueue(self, file_id, client_id, operation):
        entry = {
            "entry_id": uuid.uuid4().hex,
            "client_id": client_id,
            "operation": operation,
            "request_timestamp": _stamp(),
            "status": "pending",
        }
        self._update(file_id, lambda entries: entries.append(entry))
        return entry["entry_id"]

    def complete(self, file_id, entry_id, status):
        def mutate(entries):
            for entry in entries:
                if entry.get("entry_id") == entry_id:
                    entry["status"] = status
                    entry["completed_timestamp"] = _stamp()

        self._update(file_id, mutate)

    def _update(self, file_id, mutator):
        lock = state_lock(self.timeout)
        if not lock.acquire(wait_seconds=STATE_LOCK_WAIT_SECONDS):
            raise FSError("System is busy, please retry later.")
        try:
            path = self.queue_path(file_id)
            entries = read_json(path, [])
            if not isinstance(entries, list):
                entries = []
            mutator(entries)
            if len(entries) > MAX_QUEUE_ENTRIES:
                entries = entries[-MAX_QUEUE_ENTRIES:]
            write_json_atomic(path, entries)
        finally:
            lock.release()
