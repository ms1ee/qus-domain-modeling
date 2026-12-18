"""Cross-process file locks implemented with exclusive lock files in temp/locks/.

A lock is considered abandoned once its age exceeds the operation timeout,
in which case it is removed automatically.
"""

import hashlib
import json
import os
import re
import time

from distributed_fs.errors import FSError
from distributed_fs.paths import LOCKS_DIR

DEFAULT_BUSY_MESSAGE = "File is being written by another process, please retry later."
_POLL_INTERVAL = 0.05


def _lock_file_name(resource):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", resource)[:64]
    digest = hashlib.sha1(resource.encode("utf-8")).hexdigest()[:16]
    return f"{safe}_{digest}.lock"


class FileLock:
    """Exclusive lock identified by a resource name.

    timeout: seconds after which a held lock is considered stale.
    wait:    seconds to keep retrying before raising FSError when busy.
    """

    def __init__(self, resource, timeout=30, wait=0.0, busy_message=None):
        self.resource = resource
        self.timeout = float(timeout)
        self.wait = float(wait)
        self.busy_message = busy_message or DEFAULT_BUSY_MESSAGE
        self.path = os.path.join(LOCKS_DIR, _lock_file_name(resource))
        self._held = False

    def _is_expired(self):
        try:
            acquired_at = os.path.getmtime(self.path)
        except OSError:
            return False
        return time.time() - acquired_at > self.timeout

    def _remove_file(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def acquire(self):
        os.makedirs(LOCKS_DIR, exist_ok=True)
        deadline = time.time() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_expired():
                    self._remove_file()
                    continue
                if time.time() >= deadline:
                    raise FSError(self.busy_message)
                time.sleep(_POLL_INTERVAL)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({
                    "resource": self.resource,
                    "pid": os.getpid(),
                    "acquired_at": time.time(),
                    "timeout": self.timeout,
                }, handle)
            self._held = True
            return self

    def release(self):
        if self._held:
            self._held = False
            self._remove_file()

    def __enter__(self):
        return self.acquire()

    def __exit__(self, exc_type, exc_value, traceback):
        self.release()
        return False
