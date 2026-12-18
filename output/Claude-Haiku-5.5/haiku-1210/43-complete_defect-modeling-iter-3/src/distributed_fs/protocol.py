"""Request/response messages stored as JSON operation-queue files in temp/."""

import os
import re
import time
import uuid

from distributed_fs.paths import TEMP_DIR, now_iso, read_json, write_json_atomic

_SAFE = re.compile(r"[^A-Za-z0-9_.-]")


def make_response(status_code, message, data=None):
    """Build a response dictionary with status code, message and data."""
    return {"status_code": status_code, "message": message, "data": data}


def submit_request(client_id, user_id, operation_type, target_file, parameters=None):
    """Create a queued request file in temp/ and return its path."""
    os.makedirs(TEMP_DIR, exist_ok=True)
    request = {
        "request_id": uuid.uuid4().hex,
        "client_id": client_id,
        "user_id": user_id,
        "operation_type": operation_type,
        "target_file": target_file,
        "parameters": parameters or {},
        "timestamp": now_iso(),
    }
    name = "req_{}_{}_{}_{}.json".format(
        time.time_ns(),
        _SAFE.sub("_", str(client_id)),
        _SAFE.sub("_", str(operation_type)),
        uuid.uuid4().hex[:8],
    )
    path = os.path.join(TEMP_DIR, name)
    write_json_atomic(path, {"request": request, "response": None})
    return path


def write_response(path, status_code, message, data=None):
    """Attach a response to a previously submitted request file."""
    record = read_json(path, {})
    if not isinstance(record, dict):
        record = {}
    record["response"] = make_response(status_code, message, data)
    record["completed_at"] = now_iso()
    write_json_atomic(path, record)
