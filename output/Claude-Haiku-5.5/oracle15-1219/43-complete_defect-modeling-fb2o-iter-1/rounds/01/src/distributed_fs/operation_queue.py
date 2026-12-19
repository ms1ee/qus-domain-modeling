"""Operation queue files kept in temp/.

Each operation writes a request file (client ID, request timestamp, operation
type, target) and updates it with the response when finished. The files remain
in temp/ after the operation completes.
"""
import os
import time
import uuid

from distributed_fs.jsonstore import read_json, write_json_atomic
from distributed_fs.paths import QUEUE_DIR

QUEUE_FILE_PREFIX = "queue_"


class OperationQueue:
    def __init__(self, queue_dir=None):
        self.queue_dir = queue_dir or QUEUE_DIR

    def submit(self, client_id, operation, target):
        request_time = time.time()
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(request_time))
        file_name = "%s%020d_%s_%s_%s.json" % (
            QUEUE_FILE_PREFIX, time.time_ns(), client_id, operation, uuid.uuid4().hex[:8])
        path = os.path.join(self.queue_dir, file_name)
        entry = {
            "client_id": client_id,
            "request_timestamp": stamp,
            "operation_type": operation,
            "target_file": target,
            "pid": os.getpid(),
            "status": "pending",
            "response": None,
        }
        write_json_atomic(path, entry)
        return path

    def complete(self, path, status_code, message):
        entry = read_json(path, None)
        if not isinstance(entry, dict):
            return
        entry["status"] = "done"
        entry["response"] = {"status_code": status_code, "message": message}
        write_json_atomic(path, entry)
