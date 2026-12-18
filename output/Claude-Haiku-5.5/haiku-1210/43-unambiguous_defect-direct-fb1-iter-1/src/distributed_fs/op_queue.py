"""Operation queue stored as JSON temp files in temp/."""

import itertools
import os
import time

from distributed_fs.jsonio import read_json, write_json
from distributed_fs.paths import TEMP_DIR

_SEQUENCE = itertools.count(1)
QUEUE_PREFIX = "queue_"


class OperationQueue:
    """Each mutating operation gets a queue file recording client, timestamp and type.

    Queue files remain in temp/ after completion; their status field is updated.
    """

    def __init__(self, directory=TEMP_DIR):
        self.directory = directory

    def submit(self, client_id, operation, target):
        serial = next(_SEQUENCE)
        name = f"{QUEUE_PREFIX}{time.time_ns()}_{client_id}_{serial}_{operation.lower()}.json"
        path = os.path.join(self.directory, name)
        write_json(path, {
            "client_id": str(client_id),
            "timestamp": time.time(),
            "operation": operation,
            "target": target,
            "status": "pending",
            "finished": None,
        })
        return path

    def complete(self, path, status):
        record = read_json(path, None)
        if not isinstance(record, dict):
            return
        record["status"] = status
        record["finished"] = time.time()
        write_json(path, record)

    def pending(self):
        result = []
        try:
            names = os.listdir(self.directory)
        except OSError:
            return result
        for name in sorted(names):
            if not name.startswith(QUEUE_PREFIX):
                continue
            record = read_json(os.path.join(self.directory, name), None)
            if isinstance(record, dict) and record.get("status") == "pending":
                result.append(record)
        return result
