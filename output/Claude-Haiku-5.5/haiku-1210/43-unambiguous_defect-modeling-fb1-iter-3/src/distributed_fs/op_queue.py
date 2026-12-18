"""Operation queue files kept in temp/.

Every operation creates a queue file recording the client ID, request
timestamp, operation type and target. The file is updated with the outcome
and remains in temp/ after the operation completes.
"""
import os
import uuid
from datetime import datetime

from distributed_fs import config_store, paths


def create_entry(client_id, operation_type, target_file):
    """Create a pending queue file and return its path."""
    now = datetime.now()
    entry_id = f"{now.strftime('%Y%m%d%H%M%S%f')}_{client_id}_{uuid.uuid4().hex[:6]}"
    path = os.path.join(paths.TEMP_DIR, f"queue_{entry_id}.json")
    record = {
        "entry_id": entry_id,
        "client_id": client_id,
        "request_timestamp": now.isoformat(timespec="microseconds"),
        "operation_type": operation_type,
        "target_file": target_file,
        "status": "pending",
    }
    config_store.write_json(path, record)
    return path


def complete_entry(path, status, message=""):
    record = config_store.read_json(path, None)
    if not isinstance(record, dict):
        return
    record["status"] = status
    record["message"] = message
    record["completed_at"] = datetime.now().isoformat(timespec="microseconds")
    config_store.write_json(path, record)
