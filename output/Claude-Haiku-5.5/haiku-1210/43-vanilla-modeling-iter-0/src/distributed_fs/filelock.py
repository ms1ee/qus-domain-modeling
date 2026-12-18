"""Inter-process locks implemented with exclusive lock files in temp/.

A lock is acquired by creating temp/<name>.lock with O_CREAT | O_EXCL, which
works identically on Windows, Linux and macOS. Locks older than the operation
timeout are considered abandoned and are removed automatically.
"""

import json
import os
import time
from contextlib import contextmanager

from distributed_fs import config
from distributed_fs.errors import DFSError


def lock_path(name):
    """Return the lock file path for a resource name."""
    return os.path.join(config.TEMP_DIR, f"{name}.lock")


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


def acquire(name, owner, timeout=config.OPERATION_TIMEOUT, wait=0.0):
    """Try to acquire the named lock.

    Waits up to `wait` seconds for the lock. Returns True on success.
    """
    os.makedirs(config.TEMP_DIR, exist_ok=True)
    path = lock_path(name)
    deadline = time.time() + max(0.0, wait)
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if _is_stale(path, timeout):
                _remove(path)
                continue
            if time.time() >= deadline:
                return False
            time.sleep(0.05)
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({
                "owner": str(owner),
                "pid": os.getpid(),
                "acquired_at": time.time(),
                "timeout": timeout,
            }, fh)
        return True


def release(name):
    """Release the named lock by removing its lock file."""
    _remove(lock_path(name))


@contextmanager
def locked(name, timeout=config.OPERATION_TIMEOUT, wait=0.0,
           busy_message="System is busy, please retry later."):
    """Context manager that holds the named lock or raises DFSError."""
    owner = f"pid-{os.getpid()}"
    if not acquire(name, owner, timeout=timeout, wait=wait):
        raise DFSError(busy_message)
    try:
        yield
    finally:
        release(name)
