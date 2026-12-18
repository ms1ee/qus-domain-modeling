"""Operation queue kept as JSON files in temp/queue/.

Each file records client ID, request timestamp, operation type and the
response. Files remain in temp/ after the operation completes.
"""

import json
import os
import time
import uuid

from distributed_fs import paths


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{uuid.uuid4().hex}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(tmp_path, path)


def enqueue(request):
    """Record a new request in the queue directory and return its file path."""
    os.makedirs(paths.QUEUE_DIR, exist_ok=True)
    stamp = int(request["timestamp"] * 1_000_000)
    name = (f"{stamp:020d}_{request['client_id']}_"
            f"{request['operation_type']}_{request['request_id'][:8]}.json")
    path = os.path.join(paths.QUEUE_DIR, name)
    _write_json(path, {
        "queue_file": name,
        "state": "queued",
        "request": request,
        "response": None,
    })
    return path


def complete(path, response):
    """Attach the response to a queue file and mark it completed."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            record = json.load(handle)
    except (OSError, ValueError):
        record = {"queue_file": os.path.basename(path), "request": None}
    record["state"] = "completed"
    record["response"] = response
    record["completed_at"] = time.time()
    _write_json(path, record)
