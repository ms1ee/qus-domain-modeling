"""Operation queue files kept in temp/ (they remain there after completion).

Each queued operation is written as a JSON file named queue_<clientId>_<timestamp>.json
recording the client ID, request timestamp, operation type, target file and status.
"""
import os
import re
import time

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import TEMP_DIR

_UNSAFE = re.compile(r"[^A-Za-z0-9_-]")


def enqueue_operation(client_id, user_id, operation, target, parameters=""):
    """Write a pending operation queue entry to temp/ and return its file path."""
    os.makedirs(TEMP_DIR, exist_ok=True)
    stamp = time.time_ns()
    safe_client = _UNSAFE.sub("_", str(client_id))
    path = os.path.join(TEMP_DIR, f"queue_{safe_client}_{stamp}.json")
    entry = {
        "clientId": client_id,
        "userIdentity": user_id,
        "requestTimestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "operationType": operation,
        "targetFile": target,
        "parameters": parameters,
        "statusCode": None,
        "message": "pending",
    }
    write_json(path, entry)
    return path


def complete_operation(path, status_code, message):
    """Update a queue entry with the response of the operation; the file stays in temp/."""
    entry = read_json(path, None)
    if not isinstance(entry, dict):
        return
    entry["statusCode"] = status_code
    entry["message"] = message
    entry["completedTimestamp"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    write_json(path, entry)
