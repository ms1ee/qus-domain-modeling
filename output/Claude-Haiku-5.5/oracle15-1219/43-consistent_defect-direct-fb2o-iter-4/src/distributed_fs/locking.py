"""File locks, lock-based timeouts and operation queue files in temp/."""
import json
import os
import time
import uuid

from distributed_fs import config
from distributed_fs.errors import FSError

BUSY_MESSAGE = "File is being written by another process, please retry later."


def lock_path(resource):
    return os.path.join(config.TEMP_DIR, config.safe_name(resource) + ".lock")


class FileLock:
    """Exclusive inter-process lock implemented with O_EXCL lock files.

    A lock older than ``timeout`` seconds is considered abandoned and is
    released automatically.
    """

    def __init__(self, resource, owner, timeout=None, wait=0.0,
                 busy_message=BUSY_MESSAGE):
        self.path = lock_path(resource)
        self.owner = str(owner)
        self.timeout = config.DEFAULT_OPERATION_TIMEOUT if timeout is None else timeout
        self.wait = wait
        self.busy_message = busy_message
        self.held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _remove(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def acquire(self):
        os.makedirs(config.TEMP_DIR, exist_ok=True)
        deadline = time.time() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    self._remove()
                    if not os.path.exists(self.path):
                        continue
                if time.time() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"owner": self.owner, "pid": os.getpid(),
                           "timestamp": time.time()}, handle)
            self.held = True
            return True

    def release(self):
        if self.held:
            self._remove()
            self.held = False

    def __enter__(self):
        if not self.acquire():
            raise FSError(self.busy_message)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


def cleanup_locks_of_pid(pid):
    """Remove lock files left behind by the given process id."""
    try:
        names = os.listdir(config.TEMP_DIR)
    except OSError:
        return
    for name in names:
        if not name.endswith(".lock"):
            continue
        path = os.path.join(config.TEMP_DIR, name)
        try:
            with open(path, "r", encoding="utf-8") as handle:
                info = json.load(handle)
        except (OSError, ValueError):
            continue
        if isinstance(info, dict) and info.get("pid") == pid:
            try:
                os.remove(path)
            except OSError:
                pass


def queue_path(file_name):
    return os.path.join(config.TEMP_DIR, "queue_{}.json".format(config.safe_name(file_name)))


def _update_queue(file_name, mutate):
    path = queue_path(file_name)
    data = config.load_json(path, {"file": file_name, "entries": []})
    entries = data.get("entries", []) if isinstance(data, dict) else []
    mutate(entries)
    entries = entries[-100:]
    config.save_json(path, {"file": file_name, "entries": entries})


def record_operation(file_name, client_id, operation):
    """Append a PENDING entry to temp/queue_<filename>.json and return its id."""
    request_id = "{:.6f}-{}-{}".format(time.time(), client_id, uuid.uuid4().hex[:8])
    entry = {
        "request_id": request_id,
        "client_id": client_id,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "operation": operation,
        "status": "PENDING",
    }
    with FileLock("queue_{}".format(file_name), client_id, wait=5,
                  busy_message="Operation queue is busy, please retry later."):
        _update_queue(file_name, lambda entries: entries.append(entry))
    return request_id


def finish_operation(file_name, request_id, status):
    """Update the status of a queue entry. Queue files remain in temp/."""
    def mark(entries):
        for entry in entries:
            if entry.get("request_id") == request_id:
                entry["status"] = status

    with FileLock("queue_{}".format(file_name), "queue", wait=5,
                  busy_message="Operation queue is busy, please retry later."):
        _update_queue(file_name, mark)
