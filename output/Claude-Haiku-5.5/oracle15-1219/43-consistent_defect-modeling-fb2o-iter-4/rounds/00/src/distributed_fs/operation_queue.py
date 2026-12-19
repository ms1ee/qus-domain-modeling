"""Operation queue records stored in temp/ as queue_<file_id>_<stamp>_<client>.json.

Queue files remain in temp/ after the operation completes; their status field
records the outcome.
"""

import os
from datetime import datetime

from distributed_fs.config import TEMP_DIR, read_json, write_json


class OperationQueue:
    @staticmethod
    def enqueue(file_id, client_id, operation):
        stamp = datetime.now()
        name = f"queue_{file_id}_{stamp.strftime('%Y%m%d%H%M%S%f')}_{client_id}.json"
        path = os.path.join(TEMP_DIR, name)
        write_json(
            path,
            {
                "file_id": file_id,
                "client_id": client_id,
                "operation": operation,
                "request_timestamp": stamp.isoformat(timespec="microseconds"),
                "status": "pending",
            },
        )
        return path

    @staticmethod
    def mark(path, status):
        data = read_json(path, None)
        if not isinstance(data, dict):
            return
        data["status"] = status
        data["updated_at"] = datetime.now().isoformat(timespec="microseconds")
        write_json(path, data)
