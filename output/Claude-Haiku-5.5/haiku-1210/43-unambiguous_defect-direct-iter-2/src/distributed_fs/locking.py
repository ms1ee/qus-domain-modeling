"""Cross-process locks implemented with exclusive lock files in temp/.

A lock is held while its lock file exists. Lock files older than the
operation timeout are considered stale and are released automatically.
"""

import contextlib
import json
import os
import time

from distributed_fs.errors import FSError, LockBusyError
from distributed_fs.paths import TEMP_DIR

POLL_INTERVAL = 0.05


def _lock_path(resource):
    safe = "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in resource)
    return os.path.join(TEMP_DIR, safe + ".lock")


def _remove_quiet(path):
    try:
        os.remove(path)
    except OSError:
        pass


def try_acquire(resource, timeout):
    """Try once to acquire the lock. Return the lock path, or None if busy."""
    os.makedirs(TEMP_DIR, exist_ok=True)
    path = _lock_path(resource)
    for _ in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                age = time.time() - os.path.getmtime(path)
            except OSError:
                continue
            if age <= timeout:
                return None
            # Stale lock held beyond the operation timeout: release it.
            _remove_quiet(path)
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"pid": os.getpid(), "resource": resource,
                       "acquired": time.time()}, handle)
        return path
    return None


def release(path):
    if path:
        _remove_quiet(path)


@contextlib.contextmanager
def resource_lock(resource, timeout, busy_message):
    """Acquire a lock without waiting; raise LockBusyError when busy."""
    path = try_acquire(resource, timeout)
    if path is None:
        raise LockBusyError(busy_message)
    try:
        yield
    finally:
        release(path)


@contextlib.contextmanager
def state_lock(resource, timeout):
    """Acquire a short-lived internal lock, waiting up to timeout seconds."""
    deadline = time.time() + timeout
    path = try_acquire(resource, timeout)
    while path is None:
        if time.time() >= deadline:
            raise FSError("System is busy, please retry later.")
        time.sleep(POLL_INTERVAL)
        path = try_acquire(resource, timeout)
    try:
        yield
    finally:
        release(path)
