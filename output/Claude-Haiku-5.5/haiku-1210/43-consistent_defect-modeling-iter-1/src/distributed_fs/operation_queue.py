"""Per-file operation queue records stored in temp/queue_<file_id>.json."""
import os
import time

from distributed_fs.config import TEMP_DIR, load_json, save_json


class OperationQueue:
    def __init__(self, file_id):
        self.file_id = file_id
        self.path = os.path.join(TEMP_DIR, f"queue_{file_id}.json")

    def _load(self):
        data = load_json(self.path, {"file": self.file_id, "entries": []})
        if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
            data = {"file": self.file_id, "entries": []}
        return data

    def add(self, client_id, operation):
        data = self._load()
        data["entries"].append({
            "client_id": client_id,
            "request_timestamp": time.time(),
            "operation": operation,
            "status": "running",
        })
        save_json(self.path, data)
        return len(data["entries"]) - 1

    def update(self, index, status):
        data = self._load()
        if 0 <= index < len(data["entries"]):
            data["entries"][index]["status"] = status
            save_json(self.path, data)

    def entries(self):
        return self._load()["entries"]
