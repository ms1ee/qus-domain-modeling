"""Cross-process resource locks based on exclusive lock files in temp/."""

import json
import os
import re
import time
import uuid

from distributed_fs.config import TEMP_DIR
from distributed_fs.errors import FileBusyError

POLL_INTERVAL = 0.05
DEFAULT_BUSY_MESSAGE = "File is being written by another process, please retry later."


class ResourceLock:
    """Exclusive lock identified by a resource name.

    The lock is a file created with O_CREAT|O_EXCL in temp/. A lock whose
    file is older than the operation timeout is considered abandoned and
    is removed automatically.
    """

    def __init__(self, resource, owner, timeout, wait=0.0, busy_message=DEFAULT_BUSY_MESSAGE):
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", resource)
        self.resource = resource
        self.owner = owner
        self.timeout = float(timeout)
        self.wait = float(wait)
        self.busy_message = busy_message
        self.path = os.path.join(TEMP_DIR, safe_name + ".lock")
        self._token = uuid.uuid4().hex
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

    def _try_acquire(self):
        os.makedirs(TEMP_DIR, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._is_stale():
                    return False
                self._remove_quietly()
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "resource": self.resource,
                        "owner": self.owner,
                        "token": self._token,
                        "pid": os.getpid(),
                        "acquired_at": time.time(),
                    },
                    handle,
                )
            self._held = True
            return True
        return False

    def acquire(self):
        """Try to acquire the lock, waiting up to self.wait seconds."""
        deadline = time.time() + self.wait
        while True:
            if self._try_acquire():
                return True
            if time.time() >= deadline:
                return False
            time.sleep(POLL_INTERVAL)

    def release(self):
        if self._held:
            self._remove_quietly()
            self._held = False

    def __enter__(self):
        if not self.acquire():
            raise FileBusyError(self.busy_message)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
