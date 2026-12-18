"""Inter-process message format and operation queue files in temp/."""

import time
import uuid
import os

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import TEMP_DIR, safe_filename

STATUS_OK = 200
STATUS_ERROR = 400


def make_request(client_id, operation_type, target_file, parameters=None):
    """Build a request message."""
    return {
        "request_id": uuid.uuid4().hex,
        "client_id": client_id,
        "operation_type": operation_type,
        "target_file": target_file,
        "parameters": dict(parameters or {}),
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


def make_response(status_code, message, data=None):
    """Build a response message with status code, message and data."""
    return {"status_code": status_code, "message": message, "data": data}


class OperationQueue:
    """Records operations for a resource in temp/queue_<resource>.json.

    Queue files are kept after the operation completes.
    """

    def __init__(self, queue_dir=TEMP_DIR):
        self.queue_dir = queue_dir

    def path_for(self, resource):
        return os.path.join(self.queue_dir, f"queue_{safe_filename(resource)}.json")

    def _load(self, resource):
        data = read_json(self.path_for(resource), {"entries": []})
        if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
            data = {"entries": []}
        return data

    def enqueue(self, resource, request):
        data = self._load(resource)
        data["entries"].append({"request": request, "response": None})
        write_json(self.path_for(resource), data)
        return len(data["entries"]) - 1

    def complete(self, resource, index, response):
        data = self._load(resource)
        if 0 <= index < len(data["entries"]):
            data["entries"][index]["response"] = response
            write_json(self.path_for(resource), data)
