"""Inter-process file locks based on exclusive lock files in temp/.

Locks older than the operation timeout are considered abandoned and released
automatically.
"""

import json
import os
import re
import time

from distributed_fs.paths import TEMP_DIR
from distributed_fs.config_store import load_system_config
from distributed_fs.errors import FileBusy

_UNSAFE = re.compile(r"[^A-Za-z0-9_.-]")


class ResourceLock:
    def __init__(self, resource_name, wait_seconds=0.0, timeout_seconds=None, busy_message=None):
        self.resource_name = resource_name
        self.path = os.path.join(TEMP_DIR, _UNSAFE.sub("_", resource_name) + ".lock")
        self.wait_seconds = float(wait_seconds)
        if timeout_seconds is None:
            timeout_seconds = load_system_config().get("operation_timeout", 30)
        self.timeout_seconds = float(timeout_seconds)
        self.busy_message = busy_message or f"Resource '{resource_name}' is busy. Please retry later."
        self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout_seconds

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
                if self._is_stale():
                    self._remove_file()
                    continue
                return False
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "resource": self.resource_name,
                        "pid": os.getpid(),
                        "acquired_at": time.time(),
                        "timeout_seconds": self.timeout_seconds,
                    },
                    handle,
                )
            self._held = True
            return True
        return False

    def acquire(self):
        deadline = time.monotonic() + self.wait_seconds
        while True:
            if self.try_acquire():
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self._held:
            self._remove_file()
            self._held = False

    def __enter__(self):
        if not self.acquire():
            raise FileBusy(self.busy_message)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
