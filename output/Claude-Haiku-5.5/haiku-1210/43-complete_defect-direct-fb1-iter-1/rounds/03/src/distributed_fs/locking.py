"""File-lock based inter-process locks with operation timeout (stale lock recovery)."""
import contextlib
import json
import os
import time

from distributed_fs import paths
from distributed_fs.config_manager import load_system_config
from distributed_fs.errors import DFSError

POLL_INTERVAL = 0.05


def lock_file_path(resource):
    safe = "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in resource)
    return os.path.join(paths.LOCKS_DIR, safe + ".lock")


def operation_timeout():
    try:
        return float(load_system_config().get("operation_timeout", 30))
    except (TypeError, ValueError):
        return 30.0


def _remove_quietly(path):
    try:
        os.remove(path)
    except OSError:
        pass


def try_acquire(resource):
    """Try once to create the lock file exclusively. Stale locks are removed."""
    os.makedirs(paths.LOCKS_DIR, exist_ok=True)
    path = lock_file_path(resource)
    for _ in range(3):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                age = time.time() - os.path.getmtime(path)
            except OSError:
                continue
            if age > operation_timeout():
                _remove_quietly(path)
                continue
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"pid": os.getpid(), "resource": resource,
                       "acquired": time.time()}, fh)
        return True
    return False


def release(resource):
    _remove_quietly(lock_file_path(resource))


@contextlib.contextmanager
def resource_lock(resource, wait=0.0, busy_message=None):
    """Hold an exclusive lock on resource; raise DFSError if busy after wait seconds."""
    deadline = time.monotonic() + max(0.0, wait)
    while not try_acquire(resource):
        if time.monotonic() >= deadline:
            raise DFSError(busy_message or f"Resource {resource} is busy. Please retry later.")
        time.sleep(POLL_INTERVAL)
    try:
        yield
    finally:
        release(resource)
