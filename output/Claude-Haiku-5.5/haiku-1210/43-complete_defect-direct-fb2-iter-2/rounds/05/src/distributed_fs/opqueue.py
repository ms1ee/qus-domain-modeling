"""Operation queue stored as small JSON files in temp/.

Each operation creates a queue file recording the client ID, request
timestamp, operation type (lowercase command name) and target. Operations on
the same target wait for earlier pending operations (within the timeout) so
that they run in order. Pending records left behind by dead processes do not
block anyone. Queue files remain in temp/ after completion.
"""
import os
import time
import uuid

from .paths import TEMP_DIR
from .settings import read_json, write_json

QUEUE_PREFIX = "opqueue_"

_OP_NAMES = {
    "CREATE_FILE": "create",
    "READ_FILE": "read",
    "WRITE_FILE": "write",
    "DELETE_FILE": "delete",
    "LOGIN": "login",
    "LOGOUT": "logout",
    "CLEAR_CACHE": "clear-cache",
}


def normalize_operation(op_type):
    """Map internal operation names to lowercase command names."""
    text = str(op_type)
    if text in _OP_NAMES:
        return _OP_NAMES[text]
    return text.lower().replace("_", "-")


def _pid_from_client_id(client_id):
    """Extract the PID from a client id of the form client_<pid>."""
    try:
        return int(str(client_id).rsplit("_", 1)[-1])
    except ValueError:
        return None


def _process_alive(pid):
    if pid is None or pid <= 0:
        return False
    if os.name == "nt":  # pragma: no cover - Windows
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class OperationQueue:
    def __init__(self):
        os.makedirs(TEMP_DIR, exist_ok=True)

    def submit(self, client_id, username, op_type, target):
        timestamp = time.time()
        operation = normalize_operation(op_type)
        name = f"{QUEUE_PREFIX}{timestamp:.6f}_{client_id}_{uuid.uuid4().hex[:8]}.json"
        path = os.path.join(TEMP_DIR, name)
        write_json(path, {
            "client_id": client_id,
            "client": client_id,
            "username": username,
            "user_id": username,
            "timestamp": timestamp,
            "request_timestamp": timestamp,
            "op_type": operation,
            "operation": operation,
            "operation_type": operation,
            "target": target,
            "file": target,
            "status": "pending",
        })
        return path

    def complete(self, path, status, message):
        record = read_json(path, {})
        record.update({"status": status, "message": str(message), "completed_at": time.time()})
        write_json(path, record)

    def wait_turn(self, path, target, timeout):
        """Wait until no earlier pending operation on `target` is still running."""
        my_ts = read_json(path, {}).get("timestamp", 0)
        deadline = time.time() + timeout
        while self._has_blocker(path, target, my_ts, timeout) and time.time() < deadline:
            time.sleep(0.05)

    @staticmethod
    def _has_blocker(my_path, target, my_ts, timeout):
        now = time.time()
        try:
            names = os.listdir(TEMP_DIR)
        except OSError:
            return False
        my_abs = os.path.abspath(my_path)
        my_client = read_json(my_path, {}).get("client_id")
        for name in names:
            if not (name.startswith(QUEUE_PREFIX) and name.endswith(".json")):
                continue
            path = os.path.join(TEMP_DIR, name)
            if os.path.abspath(path) == my_abs:
                continue
            rec = read_json(path, {})
            if rec.get("status") != "pending" or rec.get("target") != target:
                continue
            if rec.get("client_id") == my_client:
                continue
            if not _process_alive(_pid_from_client_id(rec.get("client_id"))):
                continue
            ts = rec.get("timestamp", 0)
            if ts < my_ts and now - ts < timeout:
                return True
        return False
