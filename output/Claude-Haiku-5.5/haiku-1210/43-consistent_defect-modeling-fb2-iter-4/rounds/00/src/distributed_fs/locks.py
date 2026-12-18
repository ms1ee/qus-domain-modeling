"""File-lock synchronisation and the operation queue records in temp/."""
import json
import os
import time
from datetime import datetime

from .errors import BUSY_MESSAGE, FileBusyError
from .jsonio import read_json, write_json
from .paths import TEMP_DIR


class FileLock:
    """Exclusive inter-process lock based on O_CREAT | O_EXCL lock files.

    Works on Windows, Linux and macOS. A lock file older than ``timeout``
    seconds is treated as abandoned and is removed automatically.
    """

    def __init__(self, lock_path, timeout=60):
        self.lock_path = lock_path
        self.timeout = max(1, int(timeout))
        self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.lock_path)
        except OSError:
            return False
        return age > self.timeout

    def _remove_quietly(self):
        try:
            os.remove(self.lock_path)
        except OSError:
            pass

    def acquire(self, wait_seconds=0.0, owner=""):
        """Try to acquire the lock, waiting up to wait_seconds. Returns True on success."""
        os.makedirs(os.path.dirname(os.path.abspath(self.lock_path)), exist_ok=True)
        deadline = time.monotonic() + max(0.0, wait_seconds)
        while True:
            try:
                fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    self._remove_quietly()
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({
                    "owner": owner,
                    "acquired_at": datetime.now().isoformat(timespec="seconds"),
                    "timeout": self.timeout,
                }, handle)
            self._held = True
            return True

    def release(self):
        if self._held:
            self._held = False
            self._remove_quietly()

    def __enter__(self):
        if not self.acquire():
            raise FileBusyError(BUSY_MESSAGE)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


class OperationQueue:
    """Records operation requests in temp/queue_<file_id>.json.

    The queue files remain in temp/ after the operation completes.
    """

    MAX_ENTRIES = 100

    def __init__(self, temp_dir=TEMP_DIR):
        self.temp_dir = temp_dir

    def path_for(self, file_id):
        return os.path.join(self.temp_dir, f"queue_{file_id}.json")

    def _load(self, file_id):
        data = read_json(self.path_for(file_id), [])
        return data if isinstance(data, list) else []

    def record(self, file_id, client_id, operation):
        """Append a pending request. Returns its sequence number."""
        entries = self._load(file_id)
        last_seq = 0
        for entry in entries:
            if isinstance(entry, dict):
                last_seq = max(last_seq, int(entry.get("seq", 0)))
        seq = last_seq + 1
        entries.append({
            "seq": seq,
            "client_id": client_id,
            "operation": operation,
            "requested_at": datetime.now().isoformat(timespec="seconds"),
            "request_timestamp": time.time(),
            "status": "pending",
        })
        write_json(self.path_for(file_id), entries[-self.MAX_ENTRIES:])
        return seq

    def complete(self, file_id, seq, status="completed"):
        entries = self._load(file_id)
        for entry in entries:
            if isinstance(entry, dict) and entry.get("seq") == seq:
                entry["status"] = status
                entry["finished_at"] = datetime.now().isoformat(timespec="seconds")
        write_json(self.path_for(file_id), entries[-self.MAX_ENTRIES:])
