"""Operation queue files stored in temp/.

Each file has one queue file, temp/queue_<file_id>.queue, holding a list of
request entries (client ID, request timestamp, operation type, status). An
operation is executed only when no earlier request on the same file is still
pending. Queue files stay in temp/ after the operation completes.
"""

import os
import time
import uuid
from datetime import datetime

from distributed_fs.config import OPERATION_TIMEOUT_SECONDS, TEMP_DIR, read_json, write_json
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock

PENDING = "pending"


class OperationQueue:
    @staticmethod
    def queue_path(file_id):
        return os.path.join(TEMP_DIR, f"queue_{file_id}.queue")

    @staticmethod
    def _lock(file_id):
        return FileLock(os.path.join(TEMP_DIR, f"queue_{file_id}.qlock"), owner=str(os.getpid()))

    @staticmethod
    def _load(file_id):
        data = read_json(OperationQueue.queue_path(file_id), None)
        if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
            data = {"file_id": file_id, "entries": []}
        return data

    @staticmethod
    def enqueue(file_id, client_id, operation, timeout=OPERATION_TIMEOUT_SECONDS):
        """Append a request. Returns (entry_id, blocked) where blocked is True when
        another request on the same file is still pending."""
        lock = OperationQueue._lock(file_id)
        if not lock.acquire(wait=5.0):
            raise FSError("Operation queue is busy, please retry later.")
        try:
            data = OperationQueue._load(file_id)
            entries = data["entries"]
            now = time.time()
            blocking = [
                entry
                for entry in entries
                if entry.get("status") == PENDING and now - float(entry.get("epoch", 0)) <= timeout
            ]
            entry_id = uuid.uuid4().hex
            entries.append(
                {
                    "entry_id": entry_id,
                    "client_id": client_id,
                    "request_timestamp": datetime.now().isoformat(timespec="microseconds"),
                    "epoch": now,
                    "operation_type": operation,
                    "status": "rejected" if blocking else PENDING,
                }
            )
            write_json(OperationQueue.queue_path(file_id), data)
            return entry_id, bool(blocking)
        finally:
            lock.release()

    @staticmethod
    def mark(file_id, entry_id, status):
        lock = OperationQueue._lock(file_id)
        if not lock.acquire(wait=5.0):
            return
        try:
            data = OperationQueue._load(file_id)
            changed = False
            for entry in data["entries"]:
                if entry.get("entry_id") == entry_id:
                    entry["status"] = status
                    entry["finished_at"] = datetime.now().isoformat(timespec="microseconds")
                    changed = True
            if changed:
                write_json(OperationQueue.queue_path(file_id), data)
        finally:
            lock.release()
