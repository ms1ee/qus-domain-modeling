"""Operation queue records stored as queue_<file_id>.json in temp/.

Queue files are kept after the operation completes.
"""
import os
import time

from distributed_fs import paths, settings


def _safe_name(name):
    return "".join(ch if (ch.isalnum() or ch in "._-") else "_" for ch in name)


def queue_path(file_id):
    return os.path.join(paths.TEMP_DIR, f"queue_{_safe_name(file_id)}.json")


def record(file_id, client_id, operation, request_time, status):
    path = queue_path(file_id)
    data = settings.read_json(path, {})
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        data = {"file": file_id, "entries": []}
    data["entries"].append({
        "client_id": client_id,
        "request_timestamp": time.strftime("%Y-%m-%d %H:%M:%S",
                                           time.localtime(request_time)),
        "operation_type": operation,
        "status": status,
    })
    settings.write_json(path, data)
