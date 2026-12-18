"""Operation queue files in temp/ (queue_<file_id>.json).

Each entry records client ID, request timestamp, operation type and status.
Queue files remain in temp/ after operations complete.
"""

import os
import time
import uuid

from . import paths
from .config import read_json, write_json
from .locking import FileLock

MAX_RECORDS = 50


class OperationQueue:
    def __init__(self, timeout):
        self.timeout = timeout

    @staticmethod
    def _path(file_id):
        return os.path.join(paths.TEMP_DIR, f"queue_{file_id}.json")

    def _update(self, file_id, mutate):
        lock = FileLock(
            f"queue_{file_id}",
            timeout=self.timeout,
            wait=2.0,
            busy_message="Operation queue is busy. Please retry later.",
        )
        with lock:
            records = read_json(self._path(file_id), [])
            if not isinstance(records, list):
                records = []
            result = mutate(records)
            write_json(self._path(file_id), records[-MAX_RECORDS:])
            return result

    def enqueue(self, file_id, client_id, operation):
        record_id = uuid.uuid4().hex

        def add(records):
            records.append({
                "id": record_id,
                "client_id": client_id,
                "timestamp": time.time(),
                "operation": operation,
                "status": "pending",
            })

        self._update(file_id, add)
        return record_id

    def complete(self, file_id, record_id, status):
        def finish(records):
            for record in records:
                if record.get("id") == record_id:
                    record["status"] = status
                    record["finished"] = time.time()

        self._update(file_id, finish)
