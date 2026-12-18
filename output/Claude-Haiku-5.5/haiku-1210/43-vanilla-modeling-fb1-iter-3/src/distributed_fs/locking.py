"""Inter-process resource locks implemented with exclusively created lock files in temp/."""

import json
import os
import time
import uuid

from distributed_fs.config import TEMP_DIR, safe_name


class ResourceLock:
    """A named lock. A lock older than `timeout` seconds is considered stale and broken."""

    def __init__(self, resource, owner, timeout=30):
        self.resource = resource
        self.owner = owner
        self.timeout = timeout
        self.token = uuid.uuid4().hex
        self.path = os.path.join(TEMP_DIR, safe_name(resource) + ".lock")
        self.held = False

    def _read_info(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                info = json.load(handle)
            return info if isinstance(info, dict) else None
        except (OSError, ValueError):
            return None

    def _is_stale(self):
        info = self._read_info()
        if info is None:
            try:
                acquired = os.path.getmtime(self.path)
            except OSError:
                return True
        else:
            try:
                acquired = float(info.get("acquired_at", 0))
            except (TypeError, ValueError):
                acquired = 0.0
        return time.time() - acquired > self.timeout

    def _remove_file(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def try_acquire(self):
        os.makedirs(TEMP_DIR, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._is_stale():
                    return False
                self._remove_file()
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({
                    "token": self.token,
                    "owner": self.owner,
                    "resource": self.resource,
                    "acquired_at": time.time(),
                }, handle)
            self.held = True
            return True
        return False

    def acquire(self, wait=0.0):
        deadline = time.time() + wait
        while True:
            if self.try_acquire():
                return True
            if time.time() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if not self.held:
            return
        self.held = False
        info = self._read_info()
        if info is not None and info.get("token") == self.token:
            self._remove_file()
