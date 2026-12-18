"""Cross-process file locks based on exclusive lock files in temp/.

Works on Windows, Linux and macOS. Locks older than the operation timeout
are considered abandoned and are removed automatically.
"""
import json
import os
import re
import time

from distributed_fs import config_store, paths
from distributed_fs.errors import FileBusy

POLL_INTERVAL = 0.05


def _default_timeout():
    try:
        return float(config_store.load_system_config().get("operation_timeout", 30))
    except (TypeError, ValueError):
        return 30.0


class FileLock:
    """Exclusive lock identified by a resource name."""

    def __init__(self, resource_name, timeout=None):
        self.resource_name = resource_name
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", resource_name)
        self.path = os.path.join(paths.TEMP_DIR, f"lock_{safe_name}.lock")
        self.timeout = float(timeout) if timeout is not None else _default_timeout()
        self.held = False

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to `wait` seconds.

        Returns True if the lock is now held by this object.
        """
        os.makedirs(paths.TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + max(0.0, float(wait))
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except OSError:
                if self._expired() and self._remove():
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(POLL_INTERVAL)
                continue
            try:
                payload = {
                    "resource": self.resource_name,
                    "pid": os.getpid(),
                    "acquired_at": time.time(),
                    "timeout": self.timeout,
                }
                os.write(fd, json.dumps(payload).encode("utf-8"))
            finally:
                os.close(fd)
            self.held = True
            return True

    def release(self):
        if self.held:
            self._remove()
            self.held = False

    def _expired(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _remove(self):
        try:
            os.remove(self.path)
            return True
        except OSError:
            return False

    def __enter__(self):
        if not self.acquire(wait=0.0):
            raise FileBusy()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
