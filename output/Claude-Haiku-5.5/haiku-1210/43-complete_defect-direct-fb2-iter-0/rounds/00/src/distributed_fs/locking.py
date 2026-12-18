"""Cross-process lock files identified by resource name."""
import json
import os
import time
import uuid

from distributed_fs.paths import LOCKS_DIR


def _safe_name(resource):
    return "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in str(resource))


class FileLock:
    """Exclusive lock implemented with O_CREAT|O_EXCL lock files.

    A lock whose file is older than `timeout` seconds is considered stale
    (its owner is presumed dead or hung) and is removed automatically.
    """

    POLL_INTERVAL = 0.05

    def __init__(self, resource, timeout=30.0):
        self.resource = str(resource)
        self.timeout = float(timeout)
        self.path = os.path.join(LOCKS_DIR, _safe_name(resource) + ".lock")
        self._token = None

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to `wait` seconds."""
        deadline = time.monotonic() + max(0.0, float(wait))
        token = uuid.uuid4().hex
        while True:
            os.makedirs(LOCKS_DIR, exist_ok=True)
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    self._remove_quietly()
                if time.monotonic() >= deadline:
                    return False
                time.sleep(self.POLL_INTERVAL)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({
                    "resource": self.resource,
                    "pid": os.getpid(),
                    "token": token,
                    "time": time.time(),
                }, fh)
            self._token = token
            return True

    def release(self):
        """Release the lock if this object currently holds it."""
        if self._token is None:
            return
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict) and data.get("token") == self._token:
                os.remove(self.path)
        except (OSError, ValueError):
            pass
        self._token = None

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
