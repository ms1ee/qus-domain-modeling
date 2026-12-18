"""File based locking and atomic JSON helpers.

Locks are created with O_CREAT | O_EXCL inside temp/, which works identically on
Windows, Linux and macOS. A lock older than its stale threshold (the operation
timeout) is considered abandoned and is automatically broken.
"""

import copy
import json
import os
import re
import time
import uuid

from distributed_fs.errors import FileBusy
from distributed_fs.paths import TEMP_DIR

DEFAULT_STALE_SECONDS = 30
POLL_INTERVAL = 0.05
_UNSAFE = re.compile(r"[^A-Za-z0-9_.-]")


class FileLock:
    """Inter-process lock identified by a resource name."""

    def __init__(self, resource, stale_after=DEFAULT_STALE_SECONDS):
        self.resource = resource
        self.stale_after = stale_after
        self.path = os.path.join(TEMP_DIR, _UNSAFE.sub("_", resource) + ".lock")
        self.owner = f"{os.getpid()}-{uuid.uuid4().hex[:8]}"
        self.held = False

    def _try_create(self):
        os.makedirs(TEMP_DIR, exist_ok=True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"resource": self.resource, "owner": self.owner,
                       "acquired": time.time()}, handle)
        return True

    def _is_stale(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                acquired = float(json.load(handle)["acquired"])
        except (ValueError, KeyError, TypeError):
            try:
                acquired = os.path.getmtime(self.path)
            except OSError:
                return False
        except OSError:
            return False
        return (time.time() - acquired) > self.stale_after

    def _remove_quietly(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def acquire(self, timeout=0.0):
        """Try to acquire the lock, waiting up to ``timeout`` seconds."""
        deadline = time.time() + max(0.0, float(timeout))
        while True:
            if self._try_create():
                self.held = True
                return True
            if self._is_stale():
                self._remove_quietly()
                continue
            if time.time() >= deadline:
                return False
            time.sleep(POLL_INTERVAL)

    def release(self):
        if not self.held:
            return
        self.held = False
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                owner = json.load(handle).get("owner")
        except (OSError, ValueError, AttributeError):
            return
        if owner == self.owner:
            self._remove_quietly()

    def __enter__(self):
        if not self.acquire(timeout=DEFAULT_STALE_SECONDS):
            raise FileBusy("Resource is busy. Please retry later.")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


def read_json(path, default):
    """Read a JSON file, returning a copy of ``default`` if unavailable."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Atomically write JSON data (temp file followed by os.replace)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{uuid.uuid4().hex}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def update_json(path, default, mutate, lock_name,
                stale_after=DEFAULT_STALE_SECONDS, timeout=5.0):
    """Read-modify-write a JSON file under an inter-process lock.

    ``mutate(data)`` changes ``data`` in place and may return a value, which is
    returned to the caller. If ``mutate`` raises, nothing is written.
    """
    lock = FileLock(lock_name, stale_after=stale_after)
    if not lock.acquire(timeout=timeout):
        raise FileBusy("Resource is busy. Please retry later.")
    try:
        data = read_json(path, default)
        result = mutate(data)
        write_json(path, data)
        return result
    finally:
        lock.release()
