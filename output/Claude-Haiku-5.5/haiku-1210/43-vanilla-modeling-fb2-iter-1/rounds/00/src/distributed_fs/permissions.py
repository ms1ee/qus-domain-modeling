"""Access control: permission levels stored in config/permissions.json."""
from distributed_fs.config import PERMISSION_LEVELS, PERMISSIONS_FILE, read_json, write_json
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.oplog import log_operation

# Operations granted to users other than the owner, per permission level.
# The owner of a file always has full control over it; the level governs
# access by everybody else. "private" grants nothing beyond the owner.
ALLOWED_OPERATIONS = {
    "full": {"read", "write", "delete"},
    "writable": {"read", "write"},
    "readonly": {"read"},
    "private": set(),
}


def validate_level(level):
    if level not in PERMISSION_LEVELS:
        raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")


def set_level(file_id, level):
    with FileLock("permissions"):
        rules = read_json(PERMISSIONS_FILE, {})
        rules[file_id] = level
        write_json(PERMISSIONS_FILE, rules)


def remove_level(file_id):
    with FileLock("permissions"):
        rules = read_json(PERMISSIONS_FILE, {})
        if file_id in rules:
            del rules[file_id]
            write_json(PERMISSIONS_FILE, rules)


def get_level(file_id):
    # Unknown files are treated as private (most restrictive).
    return read_json(PERMISSIONS_FILE, {}).get(file_id, "private")


def is_allowed(username, owner, level, operation):
    if username == owner:
        return True
    return operation in ALLOWED_OPERATIONS.get(level, set())


def check_access(username, file_id, owner, operation):
    """Verify access, record the verification in the log, raise on denial."""
    level = get_level(file_id)
    allowed = is_allowed(username, owner, level, operation)
    log_operation(
        username,
        "PERMISSION_CHECK",
        file_id,
        level,
        "GRANTED" if allowed else "DENIED",
        f"operation={operation}",
    )
    if not allowed:
        raise FSError("Permission denied.")
