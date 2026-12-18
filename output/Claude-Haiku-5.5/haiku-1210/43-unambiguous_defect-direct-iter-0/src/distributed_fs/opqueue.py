"""Operation queue files kept in temp/.

Every operation writes a queue file recording client ID, request timestamp,
operation type and target. The file stays in temp/ after the operation completes,
with its status updated to done or failed.
"""

import os
import time
import uuid
from contextlib import contextmanager

from distributed_fs import oplog, paths
from distributed_fs.jsonio import read_json, write_json


def enqueue(client_id, username, operation, target):
    now = time.time()
    file_name = f"queue_{int(now * 1000)}_{client_id}_{operation}_{uuid.uuid4().hex[:8]}.json"
    path = os.path.join(paths.TEMP_DIR, file_name)
    write_json(path, {
        "client_id": client_id,
        "username": username,
        "operation": operation,
        "target": target,
        "timestamp": now,
        "timestamp_text": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)),
        "status": "pending",
        "error": None,
    })
    return path


def complete(path, status, error=None):
    record = read_json(path, {})
    if not isinstance(record, dict):
        record = {}
    record["status"] = status
    record["error"] = error
    record["finished"] = time.time()
    write_json(path, record)


@contextmanager
def queued(client_id, username, operation, target):
    """Context manager that records an operation in the queue and logs failures."""
    path = enqueue(client_id, username, operation, target)
    try:
        yield path
    except Exception as exc:
        complete(path, "failed", str(exc))
        oplog.log(username, operation, target, "FAILED", str(exc))
        raise
    else:
        complete(path, "done")
