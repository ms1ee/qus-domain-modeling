"""Operation queue records kept as JSON files in temp/.

Each operation writes a queue file with client ID, request timestamp and
operation type. The file stays in temp/ after the operation completes, with
its status updated to done or failed.
"""
import os
import time
from contextlib import contextmanager

from distributed_fs.jsonio import read_json, write_json
from distributed_fs.paths import TEMP_DIR


def enqueue(client_id, username, operation, target):
    request_time = time.time()
    file_name = f"queue_{client_id}_{time.time_ns()}_{operation}.json"
    path = os.path.join(TEMP_DIR, file_name)
    write_json(path, {
        "client_id": client_id,
        "user": username,
        "operation": operation,
        "target": target,
        "request_time": request_time,
        "status": "pending",
    })
    return path


def finish(path, status):
    record = read_json(path, {})
    record["status"] = status
    record["finish_time"] = time.time()
    write_json(path, record)


@contextmanager
def queued_operation(client_id, username, operation, target):
    path = enqueue(client_id, username, operation, target)
    status = "failed"
    try:
        yield path
        status = "done"
    finally:
        finish(path, status)
