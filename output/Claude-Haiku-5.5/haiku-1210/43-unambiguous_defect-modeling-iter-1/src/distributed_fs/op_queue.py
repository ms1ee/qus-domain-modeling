"""Operation queue files kept in temp/ (they remain after the operation completes)."""

import os
import re
import time
import uuid

from distributed_fs.paths import TEMP_DIR
from distributed_fs.utils import write_json_atomic

_SAFE = re.compile(r"[^A-Za-z0-9]")


def enqueue_operation(client_id, operation_type, target_file, username):
    """Record a request in temp/queue_<timestamp>_<client>_<op>_<rand>.json."""
    now_ns = time.time_ns()
    now_seconds = now_ns / 1e9
    record = {
        "client_id": client_id,
        "request_timestamp": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now_seconds)),
        "operation_type": operation_type,
        "target_file": target_file,
        "username": username,
    }
    name = (
        f"queue_{now_ns:020d}_{_SAFE.sub('', client_id)}_"
        f"{_SAFE.sub('', operation_type)}_{uuid.uuid4().hex[:8]}.json"
    )
    path = os.path.join(TEMP_DIR, name)
    write_json_atomic(path, record)
    return path
