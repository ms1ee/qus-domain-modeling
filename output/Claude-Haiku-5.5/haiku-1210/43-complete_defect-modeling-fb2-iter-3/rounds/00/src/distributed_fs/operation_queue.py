"""Operation queue entries stored as JSON files in temp/queue/.

Entries remain in temp/ after the operation completes.
"""
import os
import time
import uuid
from contextlib import contextmanager
from datetime import datetime

from distributed_fs import settings


def enqueue(client_id, operation_type, target):
    now_ns = time.time_ns()
    entry = {
        "client_id": client_id,
        "request_timestamp": datetime.now().isoformat(timespec="milliseconds"),
        "request_time_ns": now_ns,
        "operation_type": operation_type,
        "target": target,
        "status": "pending",
    }
    path = os.path.join(settings.QUEUE_DIR, f"{now_ns}_{client_id}_{uuid.uuid4().hex[:8]}.json")
    settings.write_json_atomic(path, entry)
    return path


def complete(path, status):
    entry = settings.read_json(path, {})
    if not isinstance(entry, dict):
        entry = {}
    entry["status"] = status
    entry["finished_at"] = datetime.now().isoformat(timespec="milliseconds")
    settings.write_json_atomic(path, entry)


@contextmanager
def queued(client_id, operation_type, target):
    """Record an operation in the queue directory for its whole duration."""
    path = enqueue(client_id, operation_type, target)
    try:
        yield path
    except BaseException:
        complete(path, "failed")
        raise
    complete(path, "completed")
