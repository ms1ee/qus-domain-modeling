"""Operation queue files kept in temp/ to order and record operations."""
import os
import re
import time

from distributed_fs.jsonfile import load_json, save_json
from distributed_fs.paths import TEMP_DIR
from distributed_fs.protocol import make_request

_UNSAFE = re.compile(r"[^A-Za-z0-9_.-]")


class OperationQueue:
    """Creates queue files named queue_<time>_<client>_<operation>_<id>.json."""

    def enqueue(self, client_id, user_id, operation_type, target_file, parameters=None):
        """Record a queued operation and return the path of its queue file."""
        request = make_request(operation_type, user_id, target_file, parameters)
        entry = dict(request)
        entry["client_id"] = client_id
        entry["request_timestamp"] = request["timestamp"]
        entry["status"] = "QUEUED"
        name = (
            f"queue_{time.time_ns()}_{_UNSAFE.sub('_', str(client_id))}_"
            f"{operation_type}_{request['request_id'][:8]}.json"
        )
        path = os.path.join(TEMP_DIR, name)
        save_json(path, entry)
        return path

    def complete(self, path, status):
        """Update the status of a queue file. The file is kept afterwards."""
        entry = load_json(path, {})
        if not isinstance(entry, dict) or not entry:
            return
        entry["status"] = status
        entry["finished_at"] = time.time()
        save_json(path, entry)
