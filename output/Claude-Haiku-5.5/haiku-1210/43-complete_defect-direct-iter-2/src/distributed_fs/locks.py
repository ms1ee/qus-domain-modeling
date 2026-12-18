"""Inter-process file locks implemented with exclusive lock files in temp/locks/."""
import hashlib
import json
import os
import time
import uuid

from distributed_fs import paths
from distributed_fs.errors import BusyError


class FileLock:
    """Exclusive lock identified by a resource name.

    Lock files older than ``timeout`` seconds are considered abandoned and removed.
    """

    POLL_INTERVAL = 0.05

    def __init__(self, resource, timeout=30.0, wait=5.0):
        self.resource = resource
        self.timeout = float(timeout)
        self.wait = float(wait)
        digest = hashlib.sha256(resource.encode("utf-8")).hexdigest()[:40]
        self.path = os.path.join(paths.LOCKS_DIR, digest + ".lock")
        self._fd = None
        self._token = None

    def acquire(self, wait=None):
        """Try to acquire; wait up to ``wait`` seconds. Returns True on success."""
        if wait is None:
            wait = self.wait
        os.makedirs(paths.LOCKS_DIR, exist_ok=True)
        deadline = time.monotonic() + max(0.0, float(wait))
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._expired() and self._remove_file():
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(self.POLL_INTERVAL)
                continue
            self._token = uuid.uuid4().hex
            payload = json.dumps({
                "resource": self.resource,
                "pid": os.getpid(),
                "token": self._token,
                "acquired_at": time.time(),
            }).encode("utf-8")
            os.write(fd, payload)
            self._fd = fd
            return True

    def release(self):
        if self._fd is None:
            return
        try:
            os.close(self._fd)
        finally:
            self._fd = None
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                owner = json.load(handle).get("token")
        except (OSError, ValueError, AttributeError):
            owner = None
        if owner == self._token:
            self._remove_file()

    def _expired(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _remove_file(self):
        try:
            os.remove(self.path)
            return True
        except OSError:
            return False

    def __enter__(self):
        if not self.acquire():
            raise BusyError("Resource is busy, please retry later.")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
