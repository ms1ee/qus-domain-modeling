"""Cross-process lock files with stale-lock timeout."""
import json
import os
import time

from distributed_fs.paths import LOCKS_DIR

POLL_INTERVAL_SECONDS = 0.05


def _safe_name(name):
    return "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in name)


class ResourceLock:
    """Exclusive lock implemented with O_CREAT | O_EXCL lock files in temp/locks/.

    A lock older than the operation timeout is considered abandoned and removed.
    """

    def __init__(self, resource_name, owner, timeout_seconds=30):
        self.resource_name = resource_name
        self.owner = str(owner)
        self.timeout_seconds = max(1, int(timeout_seconds))
        self.path = os.path.join(LOCKS_DIR, _safe_name(resource_name) + ".lock")
        self._held = False

    def acquire(self, wait_seconds=0.0):
        if self._held:
            return True
        try:
            os.makedirs(LOCKS_DIR, exist_ok=True)
        except OSError:
            return False
        deadline = time.monotonic() + max(0.0, float(wait_seconds))
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale() and self._remove_file():
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(POLL_INTERVAL_SECONDS)
                continue
            except OSError:
                return False
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({
                    "resource": self.resource_name,
                    "owner": self.owner,
                    "pid": os.getpid(),
                    "acquiredAt": time.time(),
                    "timeoutSeconds": self.timeout_seconds,
                }, handle)
            self._held = True
            return True

    def release(self):
        if self._held:
            self._remove_file()
            self._held = False

    def _is_stale(self):
        try:
            modified = os.path.getmtime(self.path)
        except OSError:
            return False
        return (time.time() - modified) > self.timeout_seconds

    def _remove_file(self):
        try:
            os.remove(self.path)
            return True
        except OSError:
            return False
