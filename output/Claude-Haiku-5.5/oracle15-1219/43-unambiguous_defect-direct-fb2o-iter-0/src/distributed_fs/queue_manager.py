"""Operation queue temporary files stored in temp/.

Each operation writes a request file recording client ID, request timestamp,
operation type and target. The file stays in temp/ after completion and its
status is updated.
"""

import os
import re
import time
import uuid

from distributed_fs.config import TEMP_DIR
from distributed_fs.shared_json import read_json, write_json


def _safe(text):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", str(text or "anon"))


def create_request(client_id, username, operation, target):
    """Create a pending operation queue file and return its path."""
    now = time.time()
    name = (
        f"queue_{time.time_ns():020d}_{_safe(client_id)}_"
        f"{_safe(operation)}_{uuid.uuid4().hex[:8]}.json"
    )
    path = os.path.join(TEMP_DIR, name)
    write_json(
        path,
        {
            "client_id": client_id or "-",
            "username": username or "-",
            "operation": operation,
            "target": target or "-",
            "request_timestamp": now,
            "request_time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)),
            "status": "pending",
        },
    )
    return path


def update_request(path, status, detail=""):
    """Update the status of an operation queue file."""
    data = read_json(path, {})
    if not isinstance(data, dict):
        data = {}
    data["status"] = status
    data["finished_timestamp"] = time.time()
    data["detail"] = detail
    write_json(path, data)
