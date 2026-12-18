"""Per-file operation queue files stored in temp/queue_<filename>.json."""
import os
import time

from distributed_fs import paths
from distributed_fs.jsonstore import read_json, write_json_atomic
from distributed_fs.locking import ResourceLock

MAX_QUEUE_ENTRIES = 100


class OperationQueue:
    def __init__(self, timeout=30):
        self.timeout = timeout

    @staticmethod
    def queue_path(file_name):
        return os.path.join(paths.TEMP_DIR, "queue_{}.json".format(file_name))

    def enqueue(self, file_name, client_id, operation_type):
        """Append a request record. The queue file is kept after the operation completes."""
        entry = {
            "client_id": client_id,
            "request_timestamp": time.time(),
            "request_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "operation_type": operation_type,
        }
        os.makedirs(paths.TEMP_DIR, exist_ok=True)
        path = self.queue_path(file_name)
        with ResourceLock("queue_" + file_name, self.timeout):
            data = read_json(path, {})
            entries = data.get("entries", []) if isinstance(data, dict) else []
            if not isinstance(entries, list):
                entries = []
            entries.append(entry)
            write_json_atomic(path, {"file_name": file_name, "entries": entries[-MAX_QUEUE_ENTRIES:]})
        return entry

    def entries(self, file_name):
        data = read_json(self.queue_path(file_name), {})
        entries = data.get("entries", []) if isinstance(data, dict) else []
        return entries if isinstance(entries, list) else []
