"""Cross-process file locks based on exclusive lock files in temp/.

A lock is held while its lock file exists. Locks older than their timeout are
considered abandoned and are broken automatically.
"""

import json
import os
import time
import uuid

from distributed_fs.config import TEMP_DIR

_POLL_INTERVAL = 0.05


class FileLock:
    """Named lock stored as temp/<resource>.lock."""

    def __init__(self, resource, timeout=60):
        self.resource = resource
        self.timeout = float(timeout)
        self.path = os.path.join(TEMP_DIR, f"{resource}.lock")
        self._token = None

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to `wait` seconds. Returns True on success."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.time() + wait
        token = uuid.uuid4().hex
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._remove_if_stale():
                    continue
                if time.time() >= deadline:
                    return False
                time.sleep(_POLL_INTERVAL)
                continue
            try:
                info = {
                    "resource": self.resource,
                    "token": token,
                    "pid": os.getpid(),
                    "acquired_at": time.time(),
                    "timeout": self.timeout,
                }
                os.write(fd, json.dumps(info).encode("utf-8"))
            finally:
                os.close(fd)
            self._token = token
            return True

    def _remove_if_stale(self):
        """Remove the lock file if it has exceeded its timeout. Returns True if the caller should retry."""
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                info = json.load(fh)
            acquired_at = float(info["acquired_at"])
            timeout = float(info.get("timeout", self.timeout))
        except FileNotFoundError:
            return True
        except (OSError, ValueError, KeyError, TypeError):
            try:
                acquired_at = os.path.getmtime(self.path)
            except FileNotFoundError:
                return True
            except OSError:
                return False
            timeout = self.timeout
        if time.time() - acquired_at <= timeout:
            return False
        try:
            os.remove(self.path)
            return True
        except FileNotFoundError:
            return True
        except OSError:
            return False

    def release(self):
        """Release the lock if this object still owns it."""
        if self._token is None:
            return
        token, self._token = self._token, None
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                info = json.load(fh)
            if info.get("token") != token:
                return
        except (OSError, ValueError):
            return
        try:
            os.remove(self.path)
        except OSError:
            pass
