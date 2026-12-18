"""Cross-process file locks based on exclusive lock files stored in temp/."""

import json
import os
import re
import time

from distributed_fs import settings
from distributed_fs.errors import FSError

DEFAULT_TIMEOUT = 60.0
_UNSAFE_CHARS = re.compile(r"[^A-Za-z0-9_.-]")
_RETRY_INTERVAL = 0.05


class FileLock:
    """Exclusive lock identified by a resource name.

    A lock whose lock file is older than `timeout` seconds is considered
    abandoned and is released automatically.
    """

    def __init__(self, resource, timeout=DEFAULT_TIMEOUT, wait=0.0, busy_message=None):
        self.resource = resource
        self.timeout = float(timeout)
        self.wait = float(wait)
        self.busy_message = busy_message or "Resource is busy. Please retry later."
        self.path = os.path.join(settings.TEMP_DIR, _UNSAFE_CHARS.sub("_", resource) + ".lock")
        self._held = False

    def acquire(self):
        os.makedirs(settings.TEMP_DIR, exist_ok=True)
        deadline = time.time() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    self._remove()
                    continue
                if time.time() >= deadline:
                    return False
                time.sleep(_RETRY_INTERVAL)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"pid": os.getpid(), "resource": self.resource, "time": time.time()}, handle)
            self._held = True
            return True

    def release(self):
        if self._held:
            self._remove()
            self._held = False

    def _is_stale(self):
        try:
            return time.time() - os.path.getmtime(self.path) > self.timeout
        except OSError:
            return False

    def _remove(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def __enter__(self):
        if not self.acquire():
            raise FSError(self.busy_message)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
