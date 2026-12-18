"""File-lock based inter-process locking with timeout-based stale release."""
import json
import os
import re
import time
import uuid

from .errors import FSError
from .paths import LOCKS_DIR

_SAFE_NAME = re.compile(r"[^A-Za-z0-9_.-]")


class FileLock:
    """Exclusive lock implemented with an O_EXCL lock file in temp/locks/.

    A lock older than ``timeout`` seconds is considered abandoned and is
    released automatically. ``wait`` controls how long acquisition retries.
    """

    def __init__(self, resource, timeout=30.0, wait=0.0,
                 message="Resource is busy, please retry later."):
        self.resource = resource
        self.path = os.path.join(LOCKS_DIR, _SAFE_NAME.sub("_", resource) + ".lock")
        self.timeout = float(timeout)
        self.wait = float(wait)
        self.message = message
        self._token = None

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _try_create(self):
        os.makedirs(LOCKS_DIR, exist_ok=True)
        token = uuid.uuid4().hex
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        try:
            payload = {
                "pid": os.getpid(),
                "resource": self.resource,
                "acquired_at": time.time(),
                "token": token,
            }
            os.write(fd, json.dumps(payload).encode("utf-8"))
        finally:
            os.close(fd)
        self._token = token
        return True

    def acquire(self):
        """Try to acquire the lock. Returns True on success."""
        deadline = time.monotonic() + self.wait
        while True:
            if self._try_create():
                return True
            if self._is_stale():
                try:
                    os.remove(self.path)
                except OSError:
                    pass
                continue
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        """Release the lock if this object holds it."""
        if self._token is None:
            return
        token, self._token = self._token, None
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if data.get("token") != token:
                return
        except (OSError, ValueError):
            return
        try:
            os.remove(self.path)
        except OSError:
            pass

    def __enter__(self):
        if not self.acquire():
            raise FSError(self.message)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
