"""Shared helpers: errors, logging, JSON storage, file locks and operation queue."""
import json
import os
import threading
import time
import uuid

from distributed_fs.config import LOCK_DIR, LOGS_DIR, LOG_FILE, QUEUE_DIR, TEMP_DIR

OPERATION_TIMEOUT = 30
_log_mutex = threading.Lock()


class FileSystemError(Exception):
    """Error reported to the user; its message is shown verbatim."""


def now_str():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def log_operation(user_id, operation, target, result, detail=""):
    """Append one entry to logs/operations.log."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    line = (f"{now_str()} | user_id={user_id} | operation={operation} | target={target} "
            f"| result={result} | detail={detail}\n")
    with _log_mutex:
        with open(LOG_FILE, "a", encoding="utf-8", newline="") as handle:
            handle.write(line)


def write_text_atomic(path, text):
    """Write text to path atomically (temp file in temp/, then rename)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    os.makedirs(TEMP_DIR, exist_ok=True)
    tmp = os.path.join(TEMP_DIR, f"{uuid.uuid4().hex}.tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    os.replace(tmp, path)


def read_json(path, default):
    """Read a JSON file; return a copy of default if missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return json.loads(json.dumps(default))


def write_json(path, data):
    write_text_atomic(path, json.dumps(data, indent=2, sort_keys=True))


class FileLock:
    """Cross-process lock based on exclusive creation of a lock file.

    A lock older than the operation timeout is considered stale and is broken.
    """

    def __init__(self, resource, timeout=OPERATION_TIMEOUT):
        os.makedirs(LOCK_DIR, exist_ok=True)
        safe = "".join(c if (c.isalnum() or c in "-_") else "_" for c in resource)
        self.path = os.path.join(LOCK_DIR, safe + ".lock")
        self.timeout = timeout
        self.held = False

    def _expired(self):
        try:
            return time.time() - os.path.getmtime(self.path) > self.timeout
        except OSError:
            return True

    def _remove(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def try_acquire(self, owner="unknown"):
        os.makedirs(LOCK_DIR, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._expired():
                    return False
                self._remove()
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"owner": str(owner), "pid": os.getpid(),
                           "acquired_at": time.time()}, handle)
            self.held = True
            return True
        return False

    def acquire(self, owner="unknown", attempts=200, delay=0.05):
        for _ in range(attempts):
            if self.try_acquire(owner):
                return True
            time.sleep(delay)
        return False

    def release(self):
        if self.held:
            self._remove()
            self.held = False


def update_json(path, default, updater, lock_name):
    """Read-modify-write a JSON file while holding a named lock.

    The updater receives the loaded data and may return a value. If the updater
    raises, nothing is written.
    """
    lock = FileLock(lock_name)
    if not lock.acquire(owner=f"pid{os.getpid()}"):
        raise FileSystemError("System is busy, please retry later.")
    try:
        data = read_json(path, default)
        result = updater(data)
        write_json(path, data)
        return result
    finally:
        lock.release()


def record_queue_entry(client_id, operation, target):
    """Create an operation queue file in temp/ and return its path.

    The file records client ID, request timestamp, operation type and target.
    It is kept in temp/ after the operation completes.
    """
    os.makedirs(QUEUE_DIR, exist_ok=True)
    safe_client = "".join(c if (c.isalnum() or c in "-_") else "_" for c in str(client_id))
    name = f"queue_{time.time_ns()}_{safe_client}_{uuid.uuid4().hex[:8]}.json"
    path = os.path.join(QUEUE_DIR, name)
    timestamp = time.time()
    write_json(path, {
        "client_id": client_id,
        "request_timestamp": timestamp,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp)),
        "operation": operation,
        "operation_type": operation,
        "target": target,
        "status": "pending",
    })
    return path


def complete_queue_entry(path, status):
    """Mark an operation queue file as completed/failed. The file is kept."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return
    data["status"] = status
    data["finished_at"] = time.time()
    write_json(path, data)
