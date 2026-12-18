"""File-based locks for inter-process synchronization.

A lock is an exclusively created file in temp/. A lock older than the
operation timeout is considered abandoned and is removed automatically.
"""
import json
import os
import time
from contextlib import contextmanager

from distributed_fs import paths

DEFAULT_TIMEOUT = 60


def lock_path(resource):
    safe = "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in resource)
    return os.path.join(paths.TEMP_DIR, safe + ".lock")


def _remove(path):
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def try_acquire(resource, owner, timeout=DEFAULT_TIMEOUT):
    """Try once to acquire the lock. Returns True on success."""
    os.makedirs(paths.TEMP_DIR, exist_ok=True)
    path = lock_path(resource)
    for _ in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                age = time.time() - os.path.getmtime(path)
            except FileNotFoundError:
                continue
            if age <= timeout:
                return False
            # Timed out: release the stale lock and retry once.
            _remove(path)
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"resource": resource, "owner": owner,
                       "pid": os.getpid(), "acquired_at": time.time()}, handle)
        return True
    return False


def release(resource):
    _remove(lock_path(resource))


@contextmanager
def held(resource, owner, wait=0.0, timeout=DEFAULT_TIMEOUT):
    """Context manager yielding True if the lock was acquired, else False."""
    deadline = time.time() + wait
    acquired = try_acquire(resource, owner, timeout)
    while not acquired and time.time() < deadline:
        time.sleep(0.05)
        acquired = try_acquire(resource, owner, timeout)
    try:
        yield acquired
    finally:
        if acquired:
            release(resource)
