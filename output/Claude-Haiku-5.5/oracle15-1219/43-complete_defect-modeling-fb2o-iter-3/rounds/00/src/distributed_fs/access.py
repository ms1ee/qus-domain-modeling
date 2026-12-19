"""Permission levels, access checks and permission storage."""

from distributed_fs.config import PERMISSIONS_FILE, read_json, write_json
from distributed_fs.logger import log_permission_check

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_LEVEL = "private"


def is_valid_level(level):
    return level in PERMISSION_LEVELS


def is_allowed(requester, owner, level, operation):
    """Decide whether ``requester`` may perform ``operation`` (read/write/delete).

    - The owner always has full access.
    - full: everyone may read, write and delete.
    - writable: everyone may read and write, only the owner may delete.
    - readonly: everyone may read, only the owner may write or delete.
    - private: only the owner may access the file.
    """
    if requester == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False


def load_permissions():
    return read_json(PERMISSIONS_FILE, {}) or {}


def get_level(file_id):
    return load_permissions().get(file_id, DEFAULT_LEVEL)


def set_permission(file_id, level):
    permissions = load_permissions()
    permissions[file_id] = level
    write_json(PERMISSIONS_FILE, permissions)


def remove_permission(file_id):
    permissions = load_permissions()
    if file_id in permissions:
        del permissions[file_id]
        write_json(PERMISSIONS_FILE, permissions)


def check_permission(requester, file_id, owner, operation):
    """Verify permission, record the verification in the log, return bool."""
    level = get_level(file_id)
    granted = is_allowed(requester, owner, level, operation)
    log_permission_check(requester, operation, file_id, level, granted)
    return granted
