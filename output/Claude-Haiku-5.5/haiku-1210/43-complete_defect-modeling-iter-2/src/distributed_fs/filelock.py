"""Cross-platform lock files (O_CREAT | O_EXCL) stored in temp/.

A lock expires after its timeout so that a crashed process cannot block
other processes forever.
"""
import json
import os
import re
import time
import uuid

from distributed_fs import settings
from distributed_fs.exceptions import FileBusyError

DEFAULT_BUSY_MESSAGE = "File is being written by another process, please retry later."


def _safe_resource(name):
    return re.sub(r"[^A-Za-z0-9._-]", "_", name)


class FileLock:
    attempts = 3
    retry_interval = 0.1

    def __init__(
        self,
        resource_name,
        timeout_seconds=30,
        lock_dir=None,
        busy_message=DEFAULT_BUSY_MESSAGE,
    ):
        self.resource_name = resource_name
        self.timeout_seconds = int(timeout_seconds)
        self.lock_dir = lock_dir or settings.TEMP_DIR
        self.busy_message = busy_message
        self.path = os.path.join(self.lock_dir, _safe_resource(resource_name) + ".lock")
        self._token = uuid.uuid4().hex
        self._held = False

    def acquire(self):
        os.makedirs(self.lock_dir, exist_ok=True)
        for _ in range(self.attempts):
            if self._try_create():
                return self
            if self._remove_if_expired():
                continue
            time.sleep(self.retry_interval)
        raise FileBusyError(self.busy_message)

    def _try_create(self):
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        now = time.time()
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "resource_name": self.resource_name,
                    "pid": os.getpid(),
                    "token": self._token,
                    "acquired_epoch": now,
                    "acquired_at": settings.now_iso(),
                    "timeout_seconds": self.timeout_seconds,
                },
                handle,
            )
        self._held = True
        return True

    def _read_holder(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                info = json.load(handle)
            return (
                float(info["acquired_epoch"]),
                float(info.get("timeout_seconds", self.timeout_seconds)),
            )
        except FileNotFoundError:
            raise
        except (OSError, ValueError, KeyError, TypeError):
            # Lock file is unreadable or still being written: fall back to mtime.
            return os.path.getmtime(self.path), float(self.timeout_seconds)

    def _remove_if_expired(self):
        try:
            acquired, timeout = self._read_holder()
        except FileNotFoundError:
            return True
        if time.time() - acquired < timeout:
            return False
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass
        except OSError:
            return False
        return True

    def release(self):
        if not self._held:
            return
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                info = json.load(handle)
            if isinstance(info, dict) and info.get("token") == self._token:
                os.remove(self.path)
        except (OSError, ValueError):
            pass
        self._held = False

    def __enter__(self):
        return self.acquire()

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
