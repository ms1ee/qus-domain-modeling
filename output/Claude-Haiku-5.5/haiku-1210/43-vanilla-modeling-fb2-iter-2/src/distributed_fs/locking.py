"""Cross-process file lock based on exclusive lock files with timeout-based release."""
import json
import os
import re
import time

from distributed_fs.errors import FSError
from distributed_fs.paths import TEMP_DIR

POLL_INTERVAL = 0.05
DEFAULT_BUSY_MESSAGE = "Resource is busy, please retry later."


def _safe_name(resource):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", resource)


class FileLock:
    """Lock identified by a resource name. Locks older than stale_after are released automatically."""

    def __init__(self, resource, owner="unknown", timeout=0.0, stale_after=30.0, busy_message=None):
        self.resource = resource
        self.owner = owner
        self.timeout = max(0.0, float(timeout))
        self.stale_after = float(stale_after)
        self.busy_message = busy_message or DEFAULT_BUSY_MESSAGE
        self.path = os.path.join(TEMP_DIR, f"lock_{_safe_name(resource)}.lock")
        self._held = False

    def acquire(self):
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    self._remove_file()
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(POLL_INTERVAL)
                continue
            info = {
                "owner": self.owner,
                "pid": os.getpid(),
                "resource": self.resource,
                "acquired": time.time(),
            }
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(info, handle)
            self._held = True
            return True

    def release(self):
        if self._held:
            self._remove_file()
            self._held = False

    def _is_stale(self):
        try:
            acquired = os.path.getmtime(self.path)
        except OSError:
            return False
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                info = json.load(handle)
            acquired = float(info.get("acquired", acquired))
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        return time.time() - acquired > self.stale_after

    def _remove_file(self):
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
