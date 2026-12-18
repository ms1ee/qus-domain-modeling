"""File-based locks kept in temp/ using O_EXCL lock files with staleness timeout.

Works on Windows, Linux and macOS without third-party packages.
"""

import json
import os
import time

from distributed_fs.common import TEMP_DIR

POLL_INTERVAL = 0.05


def _lock_path(resource):
    safe = "".join(ch if (ch.isalnum() or ch in "-._") else "_" for ch in resource)
    return os.path.join(TEMP_DIR, f"{safe}.lock")


def _is_stale(path, timeout):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            info = json.load(fh)
        acquired = float(info.get("acquired_at", 0))
    except (OSError, ValueError, AttributeError, TypeError):
        try:
            acquired = os.path.getmtime(path)
        except OSError:
            return False
    return (time.time() - acquired) > timeout


def acquire_lock(resource, owner, timeout, wait=0.0):
    """Try to acquire the named lock. Returns True on success, False if busy.

    Locks older than `timeout` seconds are considered abandoned and removed.
    """
    os.makedirs(TEMP_DIR, exist_ok=True)
    path = _lock_path(resource)
    deadline = time.time() + max(0.0, wait)
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if _is_stale(path, timeout):
                try:
                    os.remove(path)
                except FileNotFoundError:
                    pass
                continue
            if time.time() >= deadline:
                return False
            time.sleep(POLL_INTERVAL)
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(
                {
                    "resource": resource,
                    "owner": owner,
                    "pid": os.getpid(),
                    "acquired_at": time.time(),
                },
                fh,
            )
        return True


def release_lock(resource, owner):
    """Release the named lock if it is held by `owner`."""
    path = _lock_path(resource)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            info = json.load(fh)
    except (OSError, ValueError):
        return
    if not isinstance(info, dict) or info.get("owner") != owner:
        return
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
