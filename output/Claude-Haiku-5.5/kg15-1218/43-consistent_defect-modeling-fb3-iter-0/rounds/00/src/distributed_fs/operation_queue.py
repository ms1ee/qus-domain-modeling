"""Operation queue records stored in temp/.

Each operation writes a queue file named queue_<file>_<client>_<time>.json.
Queue files remain in temp/ after the operation completes.
"""
import os
import re
import time

from distributed_fs.fileutil import write_json_atomic
from distributed_fs.paths import TEMP_DIR

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]")


class OperationQueue:
    """Records completed or pending operations in temp/."""

    def record(self, request, status):
        os.makedirs(TEMP_DIR, exist_ok=True)
        target = _UNSAFE.sub("_", request.target_file or "none")
        client = _UNSAFE.sub("_", request.client_id or "client")
        name = f"queue_{target}_{client}_{time.time_ns()}.json"
        entry = request.to_dict()
        entry["status"] = status
        path = os.path.join(TEMP_DIR, name)
        write_json_atomic(path, entry)
        return path
