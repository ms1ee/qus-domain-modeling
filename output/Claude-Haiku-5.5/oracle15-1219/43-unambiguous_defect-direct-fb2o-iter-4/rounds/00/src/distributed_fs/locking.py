"""File-lock based inter-process synchronization and operation queue files.

Locks are lock files created with O_EXCL in temp/locks/. A lock older than the
operation timeout is considered stale and is released automatically.
"""
import contextlib
import json
import os
import re
import time
import uuid

from distributed_fs import config
from distributed_fs.errors import FSError

DEFAULT_BUSY = "Resource is busy, please retry later."


def operation_timeout():
    """Return the configured operation timeout in seconds."""
    try:
        return float(config.load_system_config().get("operation_timeout", 30))
    except (TypeError, ValueError):
        return 30.0


def _lock_path(resource):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", str(resource))
    return os.path.join(config.LOCK_DIR, safe + ".lock")


def _is_stale(path, timeout):
    try:
        return time.time() - os.path.getmtime(path) > timeout
    except OSError:
        return False


def acquire_lock(resource, owner, wait=0.0):
    """Try to acquire the lock for resource. Returns the lock path or None when busy."""
    os.makedirs(config.LOCK_DIR, exist_ok=True)
    path = _lock_path(resource)
    deadline = time.time() + max(0.0, float(wait))
    timeout = operation_timeout()
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if _is_stale(path, timeout):
                try:
                    os.remove(path)
                except OSError:
                    pass
                continue
            if time.time() >= deadline:
                return None
            time.sleep(0.05)
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"owner": owner, "resource": resource,
                       "pid": os.getpid(), "acquired": time.time()}, fh)
        return path


def release_lock(path):
    """Release a lock acquired with acquire_lock."""
    if path:
        try:
            os.remove(path)
        except OSError:
            pass


@contextlib.contextmanager
def file_lock(resource, owner, wait=0.0, busy_message=DEFAULT_BUSY):
    """Context manager holding the exclusive lock for resource."""
    path = acquire_lock(resource, owner, wait)
    if path is None:
        raise FSError(busy_message)
    try:
        yield path
    finally:
        release_lock(path)


def enqueue_operation(client_id, op_type, target, username=None):
    """Create an operation queue file in temp/ recording the request.

    The file is kept after the operation completes; its status is updated later.
    """
    os.makedirs(config.TEMP_DIR, exist_ok=True)
    now = time.time()
    name = (f"queue_{int(now * 1000000)}_{client_id}_{op_type.lower()}_"
            f"{uuid.uuid4().hex[:8]}.json")
    path = os.path.join(config.TEMP_DIR, name)
    config.write_json(path, {
        "client_id": client_id,
        "user": username,
        "request_timestamp": now,
        "operation": op_type,
        "target": target,
        "status": "queued",
    })
    return path


def complete_operation(path, status):
    """Update the status of an operation queue file."""
    data = config.read_json(path, {})
    if not isinstance(data, dict):
        data = {}
    data["status"] = status
    data["completed_timestamp"] = time.time()
    config.write_json(path, data)
