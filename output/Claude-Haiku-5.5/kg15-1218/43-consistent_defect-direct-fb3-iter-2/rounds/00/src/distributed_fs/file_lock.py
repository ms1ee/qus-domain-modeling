"""Lock files and operation-queue records kept in the temp/ directory."""

import os
import time

from distributed_fs import config
from distributed_fs.errors import FileBusyError

DEFAULT_BUSY_MESSAGE = "File is being written by another process. Please retry later."


class FileLock:
    """Cross-process exclusive lock based on O_EXCL lock files.

    A lock older than the operation timeout is considered stale and removed.
    """

    def __init__(self, resource, wait=0.0, busy_message=None, timeout=None):
        self.resource = resource
        self.wait = float(wait)
        self.busy_message = busy_message or DEFAULT_BUSY_MESSAGE
        if timeout is None:
            timeout = config.load_system_config().get("operation_timeout", 60)
        self.timeout = float(timeout)
        self.path = os.path.join(config.TEMP_DIR, f"{resource}.lock")
        self._fd = None

    def _is_stale(self):
        try:
            return time.time() - os.path.getmtime(self.path) > self.timeout
        except OSError:
            return False

    def _remove_quietly(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def acquire(self):
        os.makedirs(config.TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + self.wait
        stale_checked = False
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not stale_checked and self._is_stale():
                    stale_checked = True
                    self._remove_quietly()
                    continue
                if time.monotonic() >= deadline:
                    raise FileBusyError(self.busy_message)
                time.sleep(0.05)
                continue
            os.write(fd, f"{os.getpid()} {time.time()}".encode("utf-8"))
            self._fd = fd
            return self

    def release(self):
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None
            self._remove_quietly()

    def __enter__(self):
        return self.acquire()

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


def record_queue_entry(resource, client_id, operation, username):
    """Record a write-type request in temp/queue_<resource>.queue (kept after completion)."""
    path = os.path.join(config.TEMP_DIR, f"queue_{resource}.queue")
    entries = config.read_json(path, [])
    if not isinstance(entries, list):
        entries = []
    entries.append({
        "client_id": client_id,
        "username": username,
        "operation": operation,
        "timestamp": time.time(),
        "time": config.now_text(),
    })
    config.write_json(path, entries[-100:])
