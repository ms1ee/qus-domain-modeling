"""Operation queue files kept in temp/ (they remain after completion).

Each file is both the request record and the response record:
  request:  client_id, username, timestamp, operation, target, queue_position
  response: status, response.status_code, response.message
"""

import os
import time
import uuid

from distributed_fs import jsonstore, settings

PREFIX = "op_"
STATUS_PENDING = "pending"
STATUS_COMPLETED = "completed"
STATUS_FAILED = "failed"
STATUS_TIMEOUT = "timeout"


def _queue_files():
    if not os.path.isdir(settings.TEMP_DIR):
        return []
    return [
        os.path.join(settings.TEMP_DIR, name)
        for name in sorted(os.listdir(settings.TEMP_DIR))
        if name.startswith(PREFIX) and name.endswith(".json")
    ]


def _expire(timeout):
    """Mark pending requests older than the timeout; return remaining pending count."""
    now = time.time()
    pending = 0
    for path in _queue_files():
        record = jsonstore.read_json(path, None)
        if not isinstance(record, dict) or record.get("status") != STATUS_PENDING:
            continue
        if now - float(record.get("timestamp", now)) > timeout:
            record["status"] = STATUS_TIMEOUT
            record["response"] = {"status_code": 408, "message": "Operation timed out.", "data": None}
            jsonstore.write_json(path, record)
        else:
            pending += 1
    return pending


def enqueue(client_id, username, operation, target, timeout):
    """Create a queued request file and return its path."""
    position = _expire(timeout)
    now = time.time()
    name = "%s%s_%d_%s.json" % (PREFIX, client_id, int(now * 1000), uuid.uuid4().hex[:8])
    path = os.path.join(settings.TEMP_DIR, name)
    record = {
        "client_id": client_id,
        "username": username,
        "timestamp": now,
        "operation": operation,
        "target": target,
        "queue_position": position,
        "status": STATUS_PENDING,
        "response": None,
    }
    jsonstore.write_json(path, record)
    return path


def complete(path, ok, message):
    """Record the response for a queued request."""
    record = jsonstore.read_json(path, None)
    if not isinstance(record, dict):
        return
    record["status"] = STATUS_COMPLETED if ok else STATUS_FAILED
    record["completed_at"] = time.time()
    record["response"] = {
        "status_code": 200 if ok else 400,
        "message": message,
        "data": None,
    }
    jsonstore.write_json(path, record)
