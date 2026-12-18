"""Cross-process lock files stored in temp/. Works on every platform (O_EXCL creation)."""

import json
import os
import time
import uuid

from distributed_fs.paths import TEMP_DIR


def safe_name(value):
    """Turn an arbitrary string into a file-system safe token."""
    return "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in str(value))


class FileLock:
    """Exclusive lock identified by a resource name.

    Locks older than their timeout are considered abandoned and are removed
    automatically, so a crashed process cannot block the system forever.
    """

    POLL_INTERVAL = 0.05

    def __init__(self, resource, owner, timeout_seconds=30, wait_seconds=0.0):
        self.resource = str(resource)
        self.owner = str(owner)
        self.token = uuid.uuid4().hex
        self.timeout_seconds = float(timeout_seconds)
        self.wait_seconds = float(wait_seconds)
        self.path = os.path.join(TEMP_DIR, f"{safe_name(self.resource)}.lock")
        self.acquired = False

    def _try_create(self):
        os.makedirs(TEMP_DIR, exist_ok=True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "resource": self.resource,
                    "owner": self.owner,
                    "token": self.token,
                    "acquired_time": time.time(),
                    "timeout": self.timeout_seconds,
                },
                handle,
            )
        return True

    def _clear_if_stale(self):
        """Remove an expired lock. Returns True when the caller should retry immediately."""
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                info = json.load(handle)
            acquired = float(info["acquired_time"])
            timeout = float(info.get("timeout", self.timeout_seconds))
        except FileNotFoundError:
            return True
        except OSError:
            return False
        except (ValueError, KeyError, TypeError):
            try:
                acquired = os.path.getmtime(self.path)
            except OSError:
                return True
            timeout = self.timeout_seconds
        if time.time() - acquired < timeout:
            return False
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass
        except OSError:
            return False
        return True

    def acquire(self):
        """Try to take the lock, waiting up to wait_seconds. Returns True on success."""
        deadline = time.monotonic() + self.wait_seconds
        while True:
            if self._try_create():
                self.acquired = True
                return True
            if self._clear_if_stale():
                continue
            if time.monotonic() >= deadline:
                return False
            time.sleep(self.POLL_INTERVAL)

    def release(self):
        """Release the lock if this object still owns it."""
        if not self.acquired:
            return
        self.acquired = False
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                info = json.load(handle)
        except (OSError, ValueError):
            return
        if info.get("token") == self.token:
            try:
                os.remove(self.path)
            except OSError:
                pass
