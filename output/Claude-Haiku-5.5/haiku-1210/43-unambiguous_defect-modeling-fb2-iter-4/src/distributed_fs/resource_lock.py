"""Lock-file based mutual exclusion. Lock files live in temp/ and are removed on release.

Stale locks (older than the operation timeout) are removed automatically.
"""
import json
import os
import re
import time

from distributed_fs.errors import ProxyError
from distributed_fs.paths import TEMP_DIR
from distributed_fs.protocol import STATUS_BUSY

_UNSAFE = re.compile(r"[^A-Za-z0-9_.-]")
DEFAULT_BUSY_MESSAGE = "File is being written by another process, please retry later."


class ResourceLock:
    def __init__(self, resource, owner, timeout=30, wait=0.0,
                 busy_message=DEFAULT_BUSY_MESSAGE):
        self.resource = resource
        self.owner = str(owner)
        self.timeout = float(timeout)
        self.wait = float(wait)
        self.busy_message = busy_message
        self.path = os.path.join(TEMP_DIR, _UNSAFE.sub("_", resource) + ".lock")
        self._held = False

    def acquire(self):
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._expired():
                    self._remove()
                    continue
                if time.monotonic() >= deadline:
                    raise ProxyError(self.busy_message, STATUS_BUSY)
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({
                    "resource": self.resource,
                    "owner": self.owner,
                    "acquired": time.time(),
                    "timeout": self.timeout,
                }, fh)
            self._held = True
            return self

    def release(self):
        if self._held:
            self._remove()
            self._held = False

    def _expired(self):
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                info = json.load(fh)
            acquired = float(info["acquired"])
            timeout = float(info.get("timeout", self.timeout))
        except FileNotFoundError:
            return True
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            try:
                acquired = os.path.getmtime(self.path)
            except OSError:
                return True
            timeout = self.timeout
        return (time.time() - acquired) > timeout

    def _remove(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def __enter__(self):
        return self.acquire()

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
