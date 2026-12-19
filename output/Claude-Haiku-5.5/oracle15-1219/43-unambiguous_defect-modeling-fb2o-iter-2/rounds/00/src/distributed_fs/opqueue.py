"""Operation queue records stored as temporary JSON files in temp/."""

import os
import time
import uuid

from distributed_fs.common import TEMP_DIR, now_iso, write_json


class OperationQueue:
    """Each operation request is recorded as queue_<time>_<client>_<n>.json in temp/."""

    def __init__(self, directory=TEMP_DIR):
        self.directory = directory

    def record(self, client_id, operation, target):
        os.makedirs(self.directory, exist_ok=True)
        stamp = time.time()
        name = f"queue_{int(stamp * 1000000)}_{client_id}_{uuid.uuid4().hex[:8]}.json"
        path = os.path.join(self.directory, name)
        write_json(
            path,
            {
                "client_id": client_id,
                "request_timestamp": now_iso(),
                "request_time": stamp,
                "operation": operation,
                "target": target,
            },
        )
        return path
