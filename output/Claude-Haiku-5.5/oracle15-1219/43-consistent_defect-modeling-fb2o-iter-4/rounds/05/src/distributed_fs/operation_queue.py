"""Operation queue files stored in temp/.

Each file name has one queue file, temp/queue_<filename>.queue, holding the
requests made against that file (client ID, request timestamp, operation type,
status). Exclusive operations (create, write, delete) are rejected while another
exclusive request on the same file is still pending. Reads are recorded but
never block. Queue files stay in temp/ after the operation completes.
"""

import os
import time
import uuid
from datetime import datetime

from distributed_fs.config import OPERATION_TIMEOUT_SECONDS, TEMP_DIR, read_json, write_json
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock

PENDING = "pending"
READ_OPERATION = "READ_FILE"


class OperationQueue:
    @staticmethod
    def queue_path(file_name):
        return os.path.join(TEMP_DIR, f"queue_{file_name}.queue")

    @staticmethod
    def _lock(file_name):
        return FileLock(os.path.join(TEMP_DIR, f"queue_{file_name}.qlock"), owner=str(os.getpid()))

    @staticmethod
    def _load(file_name):
        data = read_json(OperationQueue.queue_path(file_name), None)
        if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
            data = {"file_name": file_name, "entries": []}
        return data

    @staticmethod
    def enqueue(file_name, client_id, operation, exclusive=True, timeout=OPERATION_TIMEOUT_SECONDS):
        """Append a request. Returns (entry_id, blocked). ``blocked`` is True only for
        exclusive requests while another exclusive request is still pending."""
        lock = OperationQueue._lock(file_name)
        if not lock.acquire(wait=5.0):
            raise FSError("Operation queue is busy, please retry later.")
        try:
            data = OperationQueue._load(file_name)
            entries = data["entries"]
            now = time.time()
            blocking = [
                entry
                for entry in entries
                if entry.get("status") == PENDING
                and entry.get("operation_type") != READ_OPERATION
                and now - float(entry.get("epoch", 0)) <= timeout
            ]
            blocked = exclusive and bool(blocking)
            entry_id = uuid.uuid4().hex
            entries.append(
                {
                    "entry_id": entry_id,
                    "client_id": client_id,
                    "request_timestamp": datetime.now().isoformat(timespec="microseconds"),
                    "epoch": now,
                    "operation_type": operation,
                    "status": "rejected" if blocked else PENDING,
                }
            )
            write_json(OperationQueue.queue_path(file_name), data)
            return entry_id, blocked
        finally:
            lock.release()

    @staticmethod
    def mark(file_name, entry_id, status):
        lock = OperationQueue._lock(file_name)
        if not lock.acquire(wait=5.0):
            return
        try:
            data = OperationQueue._load(file_name)
            changed = False
            for entry in data["entries"]:
                if entry.get("entry_id") == entry_id:
                    entry["status"] = status
                    entry["finished_at"] = datetime.now().isoformat(timespec="microseconds")
                    changed = True
            if changed:
                write_json(OperationQueue.queue_path(file_name), data)
        finally:
            lock.release()
