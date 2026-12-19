"""File metadata and permission configuration storage."""

from distributed_fs.config import METADATA_FILE, PERMISSIONS_FILE
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock
from distributed_fs.shared_json import read_json, write_json


def load_metadata():
    """Return the metadata mapping: identifier -> file entry."""
    data = read_json(METADATA_FILE, {})
    return data if isinstance(data, dict) else {}


def load_permissions():
    """Return the permission mapping: identifier -> permission level."""
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def _update(path, lock_name, mutator):
    lock = FileLock(lock_name)
    if not lock.acquire():
        raise FSError("System is busy, please retry later.")
    try:
        data = read_json(path, {})
        if not isinstance(data, dict):
            data = {}
        result = mutator(data)
        write_json(path, data)
        return result
    finally:
        lock.release()


def update_metadata(mutator):
    """Apply mutator(dict) to the metadata under a lock and persist it."""
    return _update(METADATA_FILE, "metadata", mutator)


def update_permissions(mutator):
    """Apply mutator(dict) to the permissions under a lock and persist it."""
    return _update(PERMISSIONS_FILE, "permissions", mutator)


def resolve_file(meta, username, file_name):
    """Resolve a file name to an identifier.

    The current user's own file is preferred; otherwise another user's file
    with the same name is returned. Returns None if nothing matches.
    """
    own = f"{username}_{file_name}"
    if own in meta and meta[own].get("name") == file_name:
        return own
    matches = sorted(key for key, value in meta.items() if value.get("name") == file_name)
    return matches[0] if matches else None
