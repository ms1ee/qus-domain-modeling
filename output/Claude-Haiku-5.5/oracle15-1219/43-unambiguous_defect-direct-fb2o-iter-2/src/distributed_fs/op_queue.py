"""Operation queue files kept in temp/.

Each operation writes a JSON record (client id, request timestamp, operation,
target, status). The file stays in temp/ after the operation completes.
"""

import os
import time

from distributed_fs.paths import TEMP_DIR, ensure_dir, read_json, write_json


def enqueue(client_id, operation, target, username):
    ensure_dir(TEMP_DIR)
    stamp = time.time_ns()
    name = f"queue_{stamp}_{client_id}_{os.getpid()}.json"
    path = os.path.join(TEMP_DIR, name)
    record = {
        "client_id": client_id,
        "username": username,
        "pid": os.getpid(),
        "timestamp": time.time(),
        "operation": operation,
        "target": target,
        "status": "queued",
    }
    write_json(path, record)
    return path


def complete(path, status):
    record = read_json(path, None)
    if not isinstance(record, dict):
        return
    record["status"] = status
    record["completed_at"] = time.time()
    try:
        write_json(path, record)
    except OSError:
        pass
