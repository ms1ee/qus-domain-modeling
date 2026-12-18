"""Permission levels, access checks and permission storage."""

from distributed_fs.config import PERMISSION_LEVELS, PERMISSIONS_FILE, lock_path
from distributed_fs.jsonstore import read_json, update_json
from distributed_fs.logger import log_operation

DEFAULT_LEVEL = "private"


def is_allowed(level, operation, is_owner):
    """Decide whether an operation (read, write, delete) is permitted.

    private: only the owner (who then has full control)
    full: everything, including delete
    writable: read and write, no delete
    readonly: read only
    """
    if level == "private":
        return bool(is_owner)
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False


def get_level(file_id):
    data = read_json(PERMISSIONS_FILE, {})
    level = data.get(file_id) if isinstance(data, dict) else None
    return level if level in PERMISSION_LEVELS else None


def can_access(username, owner, file_id, operation):
    """Access check without logging (used for listings and search)."""
    level = get_level(file_id) or DEFAULT_LEVEL
    return is_allowed(level, operation, username == owner)


def check_access(username, owner, file_id, operation, target):
    """Permission verification performed before a file operation; logged."""
    level = get_level(file_id) or DEFAULT_LEVEL
    allowed = is_allowed(level, operation, username == owner)
    log_operation(
        "PERMISSION_CHECK",
        user=username,
        target=target,
        result="GRANTED" if allowed else "DENIED",
        detail=f"operation={operation} permission={level}",
    )
    return allowed


def set_level(file_id, level):
    def mutator(data):
        data[file_id] = level

    update_json(PERMISSIONS_FILE, lock_path("permissions"), {}, mutator)


def remove_level(file_id):
    def mutator(data):
        data.pop(file_id, None)

    update_json(PERMISSIONS_FILE, lock_path("permissions"), {}, mutator)
