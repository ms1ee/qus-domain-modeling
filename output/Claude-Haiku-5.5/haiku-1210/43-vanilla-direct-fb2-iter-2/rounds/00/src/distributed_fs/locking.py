"""Inter-process file locks and per-file operation queue files.

A lock is an exclusive lock file created with O_EXCL in temp/. The lock file
records the owner and acquisition time; a lock older than the operation
timeout is considered expired and is released automatically.
"""
import json
import os
import time

from distributed_fs.config import TEMP_DIR, read_json, write_json_atomic
from distributed_fs.errors import BusyError

POLL_INTERVAL = 0.05
MAX_QUEUE_ENTRIES = 100


def safe_name(name):
    """Return a file-system safe version of a resource name."""
    return "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in name)


class FileLock:
    """Exclusive, cross-platform lock identified by a resource name."""

    def __init__(self, resource, timeout=30.0, lock_dir=TEMP_DIR):
        self.resource = resource
        self.timeout = float(timeout)
        self.path = os.path.join(lock_dir, f"lock_{safe_name(resource)}.lock")
        self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _remove_quietly(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def try_acquire(self):
        """Try once to take the lock. Expired locks are broken first."""
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    self._remove_quietly()
                    continue
                return False
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(
                    {"pid": os.getpid(), "resource": self.resource, "acquired_at": time.time()},
                    handle,
                )
            self._held = True
            return True
        return False

    def acquire(self, wait=True):
        """Acquire the lock, optionally waiting up to the timeout."""
        deadline = time.time() + self.timeout
        while True:
            if self.try_acquire():
                return True
            if not wait or time.time() >= deadline:
                return False
            time.sleep(POLL_INTERVAL)

    def release(self):
        if self._held:
            self._remove_quietly()
            self._held = False

    def __enter__(self):
        if not self.acquire(wait=True):
            raise BusyError("File is being written by another process. Please retry later.")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


def append_queue_entry(identifier, client_id, operation):
    """Append an entry to temp/queue_<identifier>.json and return its sequence number.

    The queue file is kept after the operation completes. Callers hold the
    file lock while appending so entries are ordered.
    """
    path = os.path.join(TEMP_DIR, f"queue_{safe_name(identifier)}.json")
    data = read_json(path, {"file": identifier, "entries": []})
    if not isinstance(data, dict):
        data = {"file": identifier, "entries": []}
    entries = data.get("entries")
    if not isinstance(entries, list):
        entries = []
    next_seq = max([int(e.get("seq", 0)) for e in entries if isinstance(e, dict)] or [0]) + 1
    entries.append(
        {
            "seq": next_seq,
            "client_id": client_id,
            "timestamp": time.time(),
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
        }
    )
    data["file"] = identifier
    data["entries"] = entries[-MAX_QUEUE_ENTRIES:]
    write_json_atomic(path, data)
    return next_seq
