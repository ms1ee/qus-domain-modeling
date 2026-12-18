"""File-based locks and operation queue records for inter-process coordination.

A lock is a lock file created atomically with O_CREAT|O_EXCL inside temp/.
Lock files older than the operation timeout are considered abandoned and removed.
Operation queue files are kept in temp/ after the operation completes.
"""
import json
import os
import time

from distributed_fs import jsonio, paths


class LockBusy(Exception):
    """Raised when a lock cannot be acquired within the allowed wait time."""


def _safe(text):
    return "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in str(text))


class FileLock:
    """Inter-process lock identified by a resource name."""

    def __init__(self, name, timeout=30.0, wait=0.0):
        self.name = name
        self.timeout = float(timeout)
        self.wait = float(wait)
        self.path = os.path.join(paths.TEMP_DIR, _safe(name) + ".lock")
        self._held = False

    def acquire(self):
        os.makedirs(paths.TEMP_DIR, exist_ok=True)
        deadline = time.time() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    self._remove()
                    continue
                if time.time() >= deadline:
                    raise LockBusy(self.name)
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(json.dumps({
                    "pid": os.getpid(),
                    "resource": self.name,
                    "acquired": time.time(),
                }))
            self._held = True
            return self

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

    def release(self):
        if self._held:
            self._remove()
            self._held = False

    def __enter__(self):
        return self.acquire()

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


def record_request(client_id, user_id, operation, target):
    """Create an operation queue file in temp/ and return its path."""
    now = time.time()
    os.makedirs(paths.TEMP_DIR, exist_ok=True)
    name = f"queue_{time.time_ns()}_{_safe(client_id or 'none')}_{_safe(operation)}_{os.getpid()}.json"
    path = os.path.join(paths.TEMP_DIR, name)
    jsonio.write_json(path, {
        "client_id": client_id,
        "user_id": user_id,
        "operation": operation,
        "target": target,
        "request_timestamp": now,
        "status": "QUEUED",
    })
    return path


def update_request(path, status):
    """Update the status of an operation queue file."""
    data = jsonio.read_json(path, {})
    if not isinstance(data, dict):
        data = {}
    data["status"] = status
    data["finished_timestamp"] = time.time()
    jsonio.write_json(path, data)
