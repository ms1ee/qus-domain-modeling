"""Storage server replicas, file index, operation queue and validation helpers."""
import hashlib
import os
import re
import time
import uuid

from distributed_fs.errors import FSError
from distributed_fs.jsonstore import load_json, save_json
from distributed_fs.paths import INDEX_FILE, SERVERS_DIR, TEMP_DIR

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def validate_file_name(file_name):
    if not isinstance(file_name, str) or not NAME_PATTERN.match(file_name):
        raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 64 characters).")
    return file_name


def file_key(owner, file_name):
    """File identifier in the {owner_id}_{file_name} format."""
    return f"{owner}_{file_name}"


def checksum(content):
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def byte_size(content):
    return len(content.encode("utf-8"))


def queue_path(key):
    return os.path.join(TEMP_DIR, f"queue_{key}.json")


class Storage:
    def __init__(self, server_names):
        self.names = list(server_names)

    # ----- storage servers -----
    def server_dir(self, server):
        return os.path.join(SERVERS_DIR, server)

    def is_available(self, server):
        path = self.server_dir(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def server_status(self):
        return {s: ("ONLINE" if self.is_available(s) else "OFFLINE") for s in self.names}

    def replica_path(self, server, owner, key):
        return os.path.join(SERVERS_DIR, server, owner, key)

    def replica_exists(self, server, owner, key):
        return os.path.isfile(self.replica_path(server, owner, key))

    def read_replica(self, server, owner, key):
        try:
            with open(self.replica_path(server, owner, key), "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        except (OSError, UnicodeDecodeError):
            return None

    def write_replica(self, server, owner, key, content):
        path = self.replica_path(server, owner, key)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.{uuid.uuid4().hex}.tmp"
        try:
            with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
                handle.write(content)
            os.replace(tmp_path, path)
        except OSError:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            raise

    def delete_replica(self, server, owner, key):
        try:
            os.remove(self.replica_path(server, owner, key))
        except OSError:
            pass

    # ----- file index -----
    def load_index(self):
        data = load_json(INDEX_FILE, {})
        return data if isinstance(data, dict) else {}

    def save_index(self, index):
        save_json(INDEX_FILE, index)

    # ----- operation queue -----
    def enqueue(self, key, client_id, operation):
        path = queue_path(key)
        records = load_json(path, [])
        if not isinstance(records, list):
            records = []
        request_id = uuid.uuid4().hex
        records.append({
            "request_id": request_id,
            "client_id": client_id,
            "operation": operation,
            "timestamp": time.time(),
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "status": "PENDING",
        })
        save_json(path, records)
        return request_id

    def update_queue(self, key, request_id, status):
        path = queue_path(key)
        records = load_json(path, [])
        if not isinstance(records, list):
            return
        for record in records:
            if isinstance(record, dict) and record.get("request_id") == request_id:
                record["status"] = status
                record["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
        save_json(path, records)
