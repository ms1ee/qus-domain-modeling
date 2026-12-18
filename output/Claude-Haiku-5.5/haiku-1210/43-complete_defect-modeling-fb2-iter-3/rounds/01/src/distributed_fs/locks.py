"""Cross-process file locks based on exclusive lock files in temp/locks/."""
import json
import os
import re
import time
import uuid

from distributed_fs import settings


class FileLock:
    """Lock identified by a resource name. Locks older than `timeout` seconds are considered stale."""

    def __init__(self, resource, timeout=30):
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", resource)
        self.path = os.path.join(settings.LOCK_DIR, safe_name + ".lock")
        self.timeout = float(timeout)
        self.owner = f"{os.getpid()}-{uuid.uuid4().hex}"
        self._held = False

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to `wait` seconds. Returns True on success."""
        os.makedirs(settings.LOCK_DIR, exist_ok=True)
        deadline = time.monotonic() + max(0.0, float(wait))
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_expired():
                    if not self._remove_stale():
                        return False
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({
                    "owner": self.owner,
                    "acquired_at": time.time(),
                    "timeout": self.timeout,
                }, handle)
            self._held = True
            return True

    def release(self):
        if not self._held:
            return
        self._held = False
        owner = None
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                owner = json.load(handle).get("owner")
        except (OSError, ValueError, AttributeError):
            owner = None
        if owner in (None, self.owner):
            try:
                os.remove(self.path)
            except OSError:
                pass

    def _age(self):
        try:
            return time.time() - os.path.getmtime(self.path)
        except OSError:
            return 0.0

    def _is_expired(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                info = json.load(handle)
            return time.time() - float(info["acquired_at"]) > float(info["timeout"])
        except (ValueError, KeyError, TypeError):
            return self._age() > self.timeout
        except OSError:
            return False

    def _remove_stale(self):
        try:
            os.remove(self.path)
            return True
        except FileNotFoundError:
            return True
        except OSError:
            return False
