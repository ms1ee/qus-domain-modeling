"""Operation queue files kept in temp/.

Each mutating operation writes a queue file named
queue_<time_ns>_client<id>_<random>.json recording client ID, request
timestamp, operation type and target. The file is updated with the final
status and stays in temp/ after the operation completes.
"""

import time
import uuid

from distributed_fs.config import TEMP_DIR
from distributed_fs.jsonstore import read_json, write_json


class OperationQueue:
    @staticmethod
    def enqueue(client_id, user, operation, target, params=None):
        TEMP_DIR.mkdir(parents=True, exist_ok=True)
        name = f"queue_{time.time_ns()}_client{client_id}_{uuid.uuid4().hex[:8]}.json"
        path = TEMP_DIR / name
        write_json(path, {
            "client_id": client_id,
            "user": user,
            "operation": operation,
            "target": target,
            "request_timestamp": time.time(),
            "params": params or {},
            "status": "pending",
        })
        return path

    @staticmethod
    def finish(path, status):
        data = read_json(path, {})
        if not isinstance(data, dict):
            data = {}
        data["status"] = status
        data["finished_timestamp"] = time.time()
        write_json(path, data)
