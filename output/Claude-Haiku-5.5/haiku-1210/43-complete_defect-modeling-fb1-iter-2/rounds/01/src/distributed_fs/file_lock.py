"""Cross-platform lock files built on exclusive file creation (O_EXCL).

Lock files are stored in temp/locks/. A lock older than its timeout is
treated as abandoned by a crashed or stalled process and is removed.
"""
import json
import os
import re
import time
import uuid

from distributed_fs.paths import LOCK_DIR


def _safe_name(resource):
    return re.sub(r"[^A-Za-z0-9._-]", "_", str(resource))


class FileLock:
    """Named inter-process lock identified by a resource name."""

    POLL_INTERVAL = 0.05

    def __init__(self, resource, owner, timeout=30):
        self.resource = str(resource)
        self.owner = str(owner)
        self.timeout = float(timeout)
        self.path = os.path.join(LOCK_DIR, _safe_name(self.resource) + ".lock")
        self.token = uuid.uuid4().hex
        self._held = False

    @property
    def held(self):
        return self._held

    def _read_info(self):
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                info = json.load(fh)
            return info if isinstance(info, dict) else None
        except (OSError, ValueError):
            return None

    def _is_stale(self):
        info = self._read_info()
        if info and "acquired_at" in info:
            try:
                acquired = float(info["acquired_at"])
            except (TypeError, ValueError):
                return True
            timeout = float(info.get("timeout", self.timeout))
        else:
            try:
                acquired = os.path.getmtime(self.path)
            except OSError:
                return False
            timeout = self.timeout
        return time.time() - acquired > timeout

    def _remove_file(self, path):
        try:
            os.remove(path)
        except OSError:
            pass

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to `wait` seconds.

        Returns True when the lock is held by this object, False otherwise.
        """
        os.makedirs(LOCK_DIR, exist_ok=True)
        deadline = time.time() + max(0.0, float(wait))
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    self._remove_file(self.path)
                    if not os.path.exists(self.path):
                        continue
                if time.time() >= deadline:
                    return False
                time.sleep(self.POLL_INTERVAL)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({
                    "resource": self.resource,
                    "owner": self.owner,
                    "token": self.token,
                    "acquired_at": time.time(),
                    "timeout": self.timeout,
                }, fh)
            self._held = True
            return True

    def release(self):
        """Release the lock if this object holds it."""
        if not self._held:
            return
        self._held = False
        info = self._read_info()
        if info is not None and info.get("token") != self.token:
            return
        self._remove_file(self.path)
