"""Operation queue files kept in temp/. Each file stores the request, its status and the response."""

import os
import re
import time
import uuid
from datetime import datetime

from distributed_fs.config import TEMP_DIR, read_json, write_json


class OperationQueue:
    PREFIX = "queue_"

    def __init__(self, directory=TEMP_DIR):
        self.directory = directory

    def enqueue(self, client_id, operation_type, target_file, request):
        stamp = time.time()
        safe_client = re.sub(r"[^A-Za-z0-9_-]", "_", str(client_id))
        name = f"{self.PREFIX}{time.time_ns()}_{safe_client}_{operation_type}_{uuid.uuid4().hex[:6]}.json"
        path = os.path.join(self.directory, name)
        entry = {
            "queue_file": name,
            "client_id": client_id,
            "request_timestamp": datetime.fromtimestamp(stamp).isoformat(timespec="milliseconds"),
            "operation_type": operation_type,
            "target_file": target_file,
            "status": "pending",
            "request": request,
            "response": None,
            "finished_at": None,
        }
        write_json(path, entry)
        return path

    def complete(self, path, response):
        entry = read_json(path, None)
        if not isinstance(entry, dict):
            return
        entry["status"] = "completed" if response.get("status_code") == 0 else "failed"
        entry["response"] = response
        entry["finished_at"] = datetime.now().isoformat(timespec="milliseconds")
        write_json(path, entry)

    def pending(self):
        result = []
        try:
            names = os.listdir(self.directory)
        except OSError:
            return result
        for name in names:
            if not name.startswith(self.PREFIX) or not name.endswith(".json"):
                continue
            entry = read_json(os.path.join(self.directory, name), None)
            if isinstance(entry, dict) and entry.get("status") == "pending":
                result.append(entry)
        return result
