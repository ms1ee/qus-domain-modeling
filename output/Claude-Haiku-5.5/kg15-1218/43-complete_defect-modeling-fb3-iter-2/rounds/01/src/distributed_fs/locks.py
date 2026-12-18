"""Cross-process file locks implemented with exclusive lock files.

Lock files live in temp/locks/. A lock older than the operation timeout is
considered abandoned and is released automatically.
"""

import json
import os
import re
import time

from distributed_fs import layout


def lock_path(resource):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", resource)
    return os.path.join(layout.LOCK_DIR, safe + ".lock")


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _is_stale(path, timeout):
    try:
        age = time.time() - os.path.getmtime(path)
    except OSError:
        return False
    return age > timeout


def acquire(resource, timeout, wait=0.0):
    """Try to acquire the named lock. Returns True on success, False if busy."""
    os.makedirs(layout.LOCK_DIR, exist_ok=True)
    path = lock_path(resource)
    deadline = time.monotonic() + max(0.0, wait)
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if _is_stale(path, timeout):
                _remove(path)
                if os.path.exists(path):
                    return False
                continue
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"resource": resource, "pid": os.getpid(),
                       "acquired_at": time.time(), "timeout": timeout}, handle)
        return True


def release(resource):
    _remove(lock_path(resource))
