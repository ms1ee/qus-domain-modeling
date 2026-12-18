"""Operation queue records stored in temp/. Records remain after completion."""

import itertools
import json
import os
import threading
import time

from distributed_fs.paths import TEMP_DIR

_sequence = itertools.count(1)
_sequence_lock = threading.Lock()


class OperationQueue:
    def __init__(self, directory=TEMP_DIR):
        self.directory = directory

    def enqueue(self, client_id, user, operation, target):
        """Create a pending queue record and return its path."""
        with _sequence_lock:
            seq = next(_sequence)
        now = time.time()
        name = f"queue_{int(now * 1000)}_{client_id}_{seq}_{operation.lower()}.json"
        record = {
            "queue_file": name,
            "client_id": client_id,
            "user": user,
            "operation": operation,
            "target": target,
            "request_timestamp": now,
            "request_time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)),
            "status": "pending",
            "result": None,
        }
        path = os.path.join(self.directory, name)
        self._write(path, record)
        return path

    def complete(self, path, status, result):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                record = json.load(fh)
        except (OSError, ValueError):
            return
        record["status"] = status
        record["result"] = result
        record["completed_timestamp"] = time.time()
        self._write(path, record)

    @staticmethod
    def _write(path, record):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".part"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=2)
        os.replace(tmp, path)
