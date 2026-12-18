"""File-lock based inter-process synchronization and operation queue files."""
import contextlib
import os
import time

from distributed_fs.errors import FSError
from distributed_fs.settings import (
    DEFAULT_OPERATION_TIMEOUT,
    TEMP_DIR,
    load_json,
    save_json,
)

BUSY_MESSAGE = "File is being written by another process, please retry later."


def _safe_name(name):
    return "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in str(name))


def lock_path(resource):
    """Lock files live in temp/ and are identified by resource name."""
    return os.path.join(TEMP_DIR, f"lock_{_safe_name(resource)}.lock")


def _remove_quietly(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _is_stale(path, timeout):
    """A lock older than the operation timeout is considered abandoned."""
    try:
        age = time.time() - os.path.getmtime(path)
    except OSError:
        return True
    return age > timeout


def try_acquire(resource, owner, timeout=DEFAULT_OPERATION_TIMEOUT):
    """Try to create the lock file exclusively. Returns True on success."""
    os.makedirs(TEMP_DIR, exist_ok=True)
    path = lock_path(resource)
    for _ in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if not _is_stale(path, timeout):
                return False
            _remove_quietly(path)  # timed out lock: release it automatically
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(
                '{"resource": "%s", "owner": "%s", "acquired_at": %f, "timeout": %d}'
                % (str(resource), str(owner), time.time(), int(timeout))
            )
        return True
    return False


def release_lock(resource):
    _remove_quietly(lock_path(resource))


@contextlib.contextmanager
def acquire_lock(resource, owner, timeout=DEFAULT_OPERATION_TIMEOUT, wait=0.0,
                 busy_message=BUSY_MESSAGE):
    """Hold an exclusive lock on resource; raise FSError if it stays busy for `wait` seconds."""
    deadline = time.monotonic() + wait
    while not try_acquire(resource, owner, timeout):
        if time.monotonic() >= deadline:
            raise FSError(busy_message)
        time.sleep(0.05)
    try:
        yield
    finally:
        release_lock(resource)


def wait_for_writers(resource, timeout=DEFAULT_OPERATION_TIMEOUT, poll=0.05):
    """Wait (bounded) while another process holds the write lock on resource."""
    path = lock_path(resource)
    deadline = time.monotonic() + timeout
    while os.path.exists(path) and not _is_stale(path, timeout):
        if time.monotonic() >= deadline:
            break
        time.sleep(poll)


def enqueue_operation(client_id, operation_type, user_id, target_file):
    """Write an operation queue entry to temp/. The file is kept after completion."""
    os.makedirs(TEMP_DIR, exist_ok=True)
    path = os.path.join(TEMP_DIR, f"queue_{time.time_ns()}_{_safe_name(client_id)}.json")
    entry = {
        "client_id": str(client_id),
        "request_timestamp": time.time(),
        "operation_type": operation_type,
        "user_id": user_id,
        "target_file": target_file,
        "status": "queued",
    }
    save_json(path, entry)
    return path


def complete_operation(path):
    entry = load_json(path, None)
    if isinstance(entry, dict):
        entry["status"] = "completed"
        save_json(path, entry)


@contextlib.contextmanager
def queued_operation(client_id, operation_type, user_id, target_file):
    path = enqueue_operation(client_id, operation_type, user_id, target_file)
    try:
        yield path
    finally:
        complete_operation(path)
