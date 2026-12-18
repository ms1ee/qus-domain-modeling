"""Cross-process resource locks based on exclusive lock files."""
import json
import os
import re
import time
import uuid

from distributed_fs.config import LOCK_DIR
from distributed_fs.fsutil import read_json

_SAFE = re.compile(r"[^A-Za-z0-9._-]")


class ResourceLock:
    """Lock identified by a resource name. Locks older than *timeout* seconds are broken."""

    def __init__(self, resource, owner, timeout=30, wait=0.0):
        os.makedirs(LOCK_DIR, exist_ok=True)
        self.resource = resource
        self.owner = str(owner)
        self.timeout = float(timeout)
        self.wait = float(wait)
        self.path = os.path.join(LOCK_DIR, _SAFE.sub("_", resource) + ".lock")
        self.token = uuid.uuid4().hex
        self._held = False

    def acquire(self):
        """Try to acquire the lock, waiting up to ``wait`` seconds. Returns True on success."""
        deadline = time.monotonic() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_expired():
                    self._break_stale()
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            except OSError:
                return False
            try:
                payload = {
                    "token": self.token,
                    "owner": self.owner,
                    "resource": self.resource,
                    "acquired_at": time.time(),
                    "timeout": self.timeout,
                }
                os.write(fd, json.dumps(payload).encode("utf-8"))
            finally:
                os.close(fd)
            self._held = True
            return True

    def release(self):
        if not self._held:
            return
        self._held = False
        data = read_json(self.path, None)
        if isinstance(data, dict) and data.get("token") == self.token:
            try:
                os.remove(self.path)
            except OSError:
                pass

    def _is_expired(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _break_stale(self):
        try:
            os.remove(self.path)
        except OSError:
            time.sleep(0.05)
