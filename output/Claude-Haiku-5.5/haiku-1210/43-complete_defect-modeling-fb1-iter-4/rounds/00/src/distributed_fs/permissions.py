"""File access permissions stored in config/permissions.json (file_id -> level)."""
from distributed_fs import paths
from distributed_fs.config import read_json, write_json
from distributed_fs.locks import resource_lock

LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_LEVEL = "private"


def get_permission(file_id):
    """Return the permission level of a file (private if unknown)."""
    value = read_json(paths.PERMISSIONS_FILE, {}).get(file_id, DEFAULT_LEVEL)
    return value if value in LEVELS else DEFAULT_LEVEL


def set_permission(file_id, level):
    if level not in LEVELS:
        raise ValueError(f"invalid permission level: {level}")
    with resource_lock("permissions", wait_seconds=5.0,
                       busy_message="Permission store is busy. Please retry later."):
        data = read_json(paths.PERMISSIONS_FILE, {})
        data[file_id] = level
        write_json(paths.PERMISSIONS_FILE, data)


def remove_permission(file_id):
    with resource_lock("permissions", wait_seconds=5.0,
                       busy_message="Permission store is busy. Please retry later."):
        data = read_json(paths.PERMISSIONS_FILE, {})
        data.pop(file_id, None)
        write_json(paths.PERMISSIONS_FILE, data)


def check_access(username, owner, level, operation):
    """Decide whether ``username`` may perform ``operation`` ('read', 'write', 'delete').

    - The owner always has full access to their own files.
    - full: everyone may read, write and delete.
    - writable: everyone may read and write, but not delete.
    - readonly: everyone may only read.
    - private: only the owner may access.
    """
    if username == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False
