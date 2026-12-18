"""Permission levels, access checks and permission configuration."""
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.paths import PERMISSIONS_FILE
from distributed_fs.storage import find_owner, make_identifier
from distributed_fs.utils import read_json, write_json

LEVELS = ("full", "writable", "readonly", "private")
OPERATIONS = ("read", "write", "delete")


def load_permissions():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def get_level(identifier):
    return load_permissions().get(identifier)


def set_level(identifier, level):
    with FileLock("permissions", 30.0):
        data = load_permissions()
        data[identifier] = level
        write_json(PERMISSIONS_FILE, data)


def remove_level(identifier):
    with FileLock("permissions", 30.0):
        data = load_permissions()
        data.pop(identifier, None)
        write_json(PERMISSIONS_FILE, data)


def is_operation_allowed(level, is_owner, operation):
    """Decide whether a user may perform operation on a file."""
    if operation not in OPERATIONS:
        return False
    if is_owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False  # private, or unknown level


def check_access(username, file_name, operation):
    """Verify permission for an operation; return (owner, level).

    Raises FSError when the file does not exist or access is denied.
    The verification is recorded in the operation log.
    """
    owner = find_owner(file_name, username)
    if owner is None:
        raise FSError("File not found.")
    identifier = make_identifier(owner, file_name)
    level = get_level(identifier) or "private"
    allowed = is_operation_allowed(level, owner == username, operation)
    log_operation(username, "PERMISSION_CHECK", identifier,
                  "GRANTED" if allowed else "DENIED",
                  f"operation={operation} permission={level}")
    if not allowed:
        raise FSError("Permission denied.")
    return owner, level
