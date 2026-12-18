"""Write locks with stale-lock timeout and per-file operation queue files."""
import json
import os
import re
import time

from distributed_fs.config import TEMP_DIR, ensure_dirs, file_lock, read_json, write_json
from distributed_fs.errors import FSError

WRITE_BUSY_MESSAGE = "File is being written by another process, please retry later."
_UNSAFE = re.compile(r"[^A-Za-z0-9_.-]")


def safe_name(value):
    """Make a string safe to use as a temp file name."""
    return _UNSAFE.sub("_", str(value))


class ResourceLock:
    """Exclusive write lock implemented with an O_EXCL lock file.

    A lock older than the operation timeout is considered abandoned and is released.
    """

    def __init__(self, resource, holder, timeout=60.0):
        ensure_dirs()
        self.path = os.path.join(TEMP_DIR, f"write_{safe_name(resource)}.lock")
        self.holder = holder
        self.timeout = float(timeout)
        self.acquired = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def acquire(self):
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._is_stale():
                    return False
                try:
                    os.remove(self.path)
                except OSError:
                    return False
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"holder": self.holder, "timestamp": time.time()}, fh)
            self.acquired = True
            return True
        return False

    def release(self):
        if self.acquired:
            self.acquired = False
            try:
                os.remove(self.path)
            except OSError:
                pass

    def __enter__(self):
        if not self.acquire():
            raise FSError(WRITE_BUSY_MESSAGE)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


class OperationQueue:
    """Records operations per file in temp/queue_<file>.json; files remain after completion."""

    MAX_ENTRIES = 100

    def _lock_name(self, file_id):
        return f"queue_{safe_name(file_id)}"

    def _path(self, file_id):
        return os.path.join(TEMP_DIR, f"{self._lock_name(file_id)}.json")

    def add(self, file_id, client_id, operation):
        ensure_dirs()
        with file_lock(self._lock_name(file_id)):
            path = self._path(file_id)
            data = read_json(path, {"file": file_id, "entries": []})
            entries = data.get("entries", [])
            seq = max([e.get("seq", 0) for e in entries] or [0]) + 1
            entries.append({
                "seq": seq,
                "client_id": client_id,
                "timestamp": time.time(),
                "operation": operation,
                "status": "pending",
            })
            data["file"] = file_id
            data["entries"] = entries[-self.MAX_ENTRIES:]
            write_json(path, data)
            return seq

    def complete(self, file_id, seq, status):
        with file_lock(self._lock_name(file_id)):
            path = self._path(file_id)
            data = read_json(path, {"file": file_id, "entries": []})
            for entry in data.get("entries", []):
                if entry.get("seq") == seq:
                    entry["status"] = status
                    entry["finished"] = time.time()
            write_json(path, data)
