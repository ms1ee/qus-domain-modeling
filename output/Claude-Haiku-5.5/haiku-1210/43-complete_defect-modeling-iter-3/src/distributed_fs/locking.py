"""Cross-process file locks built on exclusive lock files in temp/locks/."""

import json
import os
import re
import time
import uuid

from distributed_fs.errors import FSError
from distributed_fs.paths import LOCKS_DIR
from distributed_fs.settings import load_system_config

_UNSAFE_CHARS = re.compile(r"[^A-Za-z0-9_.-]")


class FileLock:
    """Exclusive lock identified by a resource name.

    The lock is a file created with O_CREAT | O_EXCL, which is atomic on all
    supported platforms. A lock whose file is older than the operation timeout
    is considered abandoned and is broken automatically.
    """

    def __init__(self, resource_name, stale_after=None):
        os.makedirs(LOCKS_DIR, exist_ok=True)
        self.resource_name = resource_name
        self.path = os.path.join(LOCKS_DIR, _UNSAFE_CHARS.sub("_", resource_name) + ".lock")
        if stale_after is None:
            stale_after = load_system_config()["operation_timeout"]
        self.stale_after = float(stale_after)
        self._token = None

    def acquire(self, wait=0.0, owner=""):
        """Try to acquire the lock, waiting up to `wait` seconds. Returns bool."""
        deadline = time.monotonic() + max(0.0, wait)
        while True:
            if self._try_create(owner):
                return True
            if self._break_if_stale():
                continue
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)

    def _try_create(self, owner):
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        token = uuid.uuid4().hex
        info = {
            "token": token,
            "owner": owner,
            "pid": os.getpid(),
            "resource": self.resource_name,
            "acquired_at": time.time(),
        }
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(info, handle)
        self._token = token
        return True

    def _break_if_stale(self):
        try:
            modified = os.path.getmtime(self.path)
        except FileNotFoundError:
            return True
        if time.time() - modified > self.stale_after:
            try:
                os.remove(self.path)
            except FileNotFoundError:
                pass
            return True
        return False

    def release(self):
        """Release the lock if this object still owns it."""
        if self._token is None:
            return
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                info = json.load(handle)
            if info.get("token") == self._token:
                os.remove(self.path)
        except (OSError, ValueError):
            pass
        self._token = None


def run_locked(resource_name, func, wait=5.0):
    """Run func while holding the named lock."""
    lock = FileLock(resource_name)
    if not lock.acquire(wait=wait, owner="system"):
        raise FSError("Resource is busy, please retry later.", 409)
    try:
        return func()
    finally:
        lock.release()
