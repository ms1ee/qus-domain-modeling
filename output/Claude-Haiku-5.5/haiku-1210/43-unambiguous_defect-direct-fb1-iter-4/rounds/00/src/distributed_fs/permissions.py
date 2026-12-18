"""Permission levels and access verification."""
from distributed_fs import paths
from distributed_fs.config import PERMISSION_LEVELS, load_json, save_json
from distributed_fs.errors import FSError
from distributed_fs.oplog import log_permission_check

# Operations allowed for each permission level.
#   full:     read, write, delete
#   writable: read, write (no delete)
#   readonly: read only
#   private:  owner only, read, write, delete
LEVEL_OPERATIONS = {
    "full": {"read", "write", "delete"},
    "writable": {"read", "write"},
    "readonly": {"read"},
    "private": {"read", "write", "delete"},
}


def is_valid_level(level):
    return level in PERMISSION_LEVELS


def is_allowed(username, owner, level, operation):
    if level not in LEVEL_OPERATIONS:
        return False
    if level == "private" and username != owner:
        return False
    return operation in LEVEL_OPERATIONS[level]


def check_access(username, owner, level, operation, target):
    """Verify access, record the verification in the log, raise if denied."""
    granted = is_allowed(username, owner, level, operation)
    log_permission_check(username, operation, target, level, granted)
    if not granted:
        raise FSError("Permission denied.")


def load_permissions():
    """Return mapping file_id -> permission level (stored in config/)."""
    return load_json(paths.PERMISSIONS_FILE, {})


def save_permissions(data):
    save_json(paths.PERMISSIONS_FILE, data)
