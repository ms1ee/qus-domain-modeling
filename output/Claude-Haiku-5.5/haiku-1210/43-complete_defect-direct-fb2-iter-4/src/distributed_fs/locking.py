"""Cross-process file lock based on exclusive lock files in temp/."""

import json
import os
import re
import time

from distributed_fs.config import DEFAULT_OPERATION_TIMEOUT, TEMP_DIR
from distributed_fs.errors import FSError

_UNSAFE = re.compile(r"[^A-Za-z0-9_.-]")


class FileLock:
    """Exclusive lock implemented with O_CREAT | O_EXCL (works on Windows, Linux, macOS).

    A lock older than stale_after seconds is considered abandoned and is broken.
    """

    POLL_INTERVAL = 0.05

    def __init__(self, name, wait_timeout=DEFAULT_OPERATION_TIMEOUT,
                 stale_after=DEFAULT_OPERATION_TIMEOUT,
                 busy_message="Resource is busy, please retry later."):
        os.makedirs(TEMP_DIR, exist_ok=True)
        self.path = os.path.join(TEMP_DIR, f"{_UNSAFE.sub('_', name)}.lock")
        self.wait_timeout = wait_timeout
        self.stale_after = stale_after
        self.busy_message = busy_message
        self._held = False

    def _try_create(self):
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"pid": os.getpid(), "time": time.time()}, handle)
        return True

    def _break_if_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        if age <= self.stale_after:
            return False
        try:
            os.remove(self.path)
        except OSError:
            return False
        return True

    def acquire(self):
        deadline = time.monotonic() + max(0.0, float(self.wait_timeout))
        while True:
            if self._try_create():
                self._held = True
                return True
            if self._break_if_stale():
                continue
            if time.monotonic() >= deadline:
                return False
            time.sleep(self.POLL_INTERVAL)

    def release(self):
        if self._held:
            self._held = False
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
