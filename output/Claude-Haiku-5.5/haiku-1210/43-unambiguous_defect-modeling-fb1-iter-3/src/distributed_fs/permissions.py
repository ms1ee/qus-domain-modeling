"""Permission table stored in config/permissions.json.

Keys are file identifiers ({owner_id}_{file_name}); values are one of
full, writable, readonly, private.

Rules for a requester who is not the owner:
  full      - read, write and delete
  writable  - read and write (no delete)
  readonly  - read only
  private   - no access
The owner always has full access to their own files.
"""
from contextlib import contextmanager

from distributed_fs import config_store, paths
from distributed_fs.errors import FSError
from distributed_fs.locks import FileLock

LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_LEVEL = "private"
ACTIONS = ("read", "write", "delete")


def load():
    data = config_store.read_json(paths.PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


@contextmanager
def _guard():
    lock = FileLock("permissions")
    if not lock.acquire(wait=5.0):
        raise FSError("Permission store is busy, please retry later.")
    try:
        yield
    finally:
        lock.release()


def get_level(identifier):
    return load().get(identifier, DEFAULT_LEVEL)


def set_level(identifier, level):
    if level not in LEVELS:
        raise FSError("Invalid permission. Use full, writable, readonly or private.")
    with _guard():
        data = load()
        data[identifier] = level
        config_store.write_json(paths.PERMISSIONS_FILE, data)


def remove_level(identifier):
    with _guard():
        data = load()
        data.pop(identifier, None)
        config_store.write_json(paths.PERMISSIONS_FILE, data)


def clear_all():
    with _guard():
        config_store.write_json(paths.PERMISSIONS_FILE, {})


def is_allowed(requester, owner, level, action):
    """Return True if requester may perform action on a file owned by owner."""
    if requester is not None and requester == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return action in ("read", "write")
    if level == "readonly":
        return action == "read"
    return False
