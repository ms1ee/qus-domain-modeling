"""Cross-process lock files and operation queue files kept in temp/."""

import datetime
import hashlib
import json
import os
import re
import time

from distributed_fs import config
from distributed_fs.errors import LockBusyError

LOCK_SUFFIX = ".lock"
DEFAULT_BUSY_MESSAGE = "Resource is busy. Please retry later."


def safe_name(resource):
    """Turn a resource name into a file-system safe, unique name."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", resource)[:64]
    digest = hashlib.sha1(resource.encode("utf-8")).hexdigest()[:10]
    return "%s_%s" % (cleaned, digest)


class FileLock(object):
    """Exclusive lock implemented with O_EXCL lock files in temp/.

    A lock whose file is older than ``timeout`` seconds is considered stale
    and is removed automatically.
    """

    def __init__(self, resource, wait=0.0, timeout=config.DEFAULT_OPERATION_TIMEOUT,
                 busy_message=DEFAULT_BUSY_MESSAGE):
        self.resource = resource
        self.wait = float(wait)
        self.timeout = float(timeout)
        self.busy_message = busy_message
        self.path = os.path.join(config.TEMP_DIR, safe_name(resource) + LOCK_SUFFIX)
        self._held = False

    def _try_create(self):
        os.makedirs(config.TEMP_DIR, exist_ok=True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"resource": self.resource, "pid": os.getpid(),
                       "acquired_at": time.time()}, handle)
        self._held = True
        return True

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _remove(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def acquire(self):
        deadline = time.monotonic() + max(0.0, self.wait)
        while True:
            if self._try_create():
                return self
            if self._is_stale():
                self._remove()
            if time.monotonic() >= deadline:
                raise LockBusyError(self.busy_message)
            time.sleep(0.05)

    def release(self):
        if self._held:
            self._remove()
            self._held = False

    def __enter__(self):
        return self.acquire()

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


def queue_path(file_id):
    """Path of the operation queue file for a file: temp/queue_<file>.json."""
    return os.path.join(config.TEMP_DIR, "queue_%s.json" % safe_name(file_id))


def record_queue_entry(file_id, client_id, operation_type,
                       timeout=config.DEFAULT_OPERATION_TIMEOUT):
    """Append a pending entry to the file's queue; returns its index."""
    with FileLock("queue:" + file_id, wait=5.0, timeout=timeout):
        path = queue_path(file_id)
        entries = config.read_json(path, [])
        entries.append({
            "client_id": client_id,
            "request_timestamp": datetime.datetime.now().isoformat(timespec="milliseconds"),
            "operation_type": operation_type,
            "target_file": file_id,
            "status": "pending",
        })
        config.write_json(path, entries)
        return len(entries) - 1


def update_queue_entry(file_id, index, status,
                       timeout=config.DEFAULT_OPERATION_TIMEOUT):
    """Update the status of a queue entry. Queue files remain after completion."""
    with FileLock("queue:" + file_id, wait=5.0, timeout=timeout):
        path = queue_path(file_id)
        entries = config.read_json(path, [])
        if isinstance(entries, list) and 0 <= index < len(entries):
            entries[index]["status"] = status
            config.write_json(path, entries)


def release_own_locks():
    """Remove lock files owned by this process; returns the number removed."""
    removed = 0
    try:
        names = os.listdir(config.TEMP_DIR)
    except OSError:
        return 0
    for name in names:
        if not name.endswith(LOCK_SUFFIX):
            continue
        path = os.path.join(config.TEMP_DIR, name)
        info = config.read_json(path, {})
        if isinstance(info, dict) and info.get("pid") == os.getpid():
            try:
                os.remove(path)
                removed += 1
            except OSError:
                pass
    return removed
