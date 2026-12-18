"""Operation queue files kept in temp/ (they remain after completion)."""
import datetime
import itertools
import os
import time

from distributed_fs import config, paths

_sequence = itertools.count(1)


def _now():
    return datetime.datetime.now().isoformat(timespec="milliseconds")


def enqueue(client_id, operation, target, parameters=None):
    """Create a queue entry for a request and return its file path."""
    safe_op = "".join(ch if ch.isalnum() else "_" for ch in operation)
    file_name = f"queue_{time.time_ns()}_{client_id}_{next(_sequence)}_{safe_op}.json"
    path = paths.temp_file(file_name)
    entry = {
        "queue_file": file_name,
        "client_id": str(client_id),
        "request_timestamp": _now(),
        "operation_type": operation,
        "target_file": target,
        "parameters": parameters or {},
        "status": "pending",
        "response": None,
    }
    config.write_json_atomic(path, entry)
    return path


def complete(path, status_code, message, data=None):
    """Record the response for a queue entry; the file stays in temp/."""
    entry = config.read_json(path, {})
    if not isinstance(entry, dict):
        entry = {}
    entry["status"] = "done" if status_code < 400 else "failed"
    entry["response"] = {"status_code": status_code, "message": message, "data": data}
    entry["completed_timestamp"] = _now()
    config.write_json_atomic(path, entry)
