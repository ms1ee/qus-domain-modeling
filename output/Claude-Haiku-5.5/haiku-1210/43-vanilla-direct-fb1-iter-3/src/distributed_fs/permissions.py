"""Permission levels and access checks (config/permissions.json)."""

from distributed_fs.config import read_json, write_json
from distributed_fs.locking import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.paths import PERMISSIONS_FILE

LEVELS = ("full", "writable", "readonly", "private")

# Operations allowed for non-private levels.
ALLOWED = {
    "full": {"read", "write", "delete"},
    "writable": {"read", "write"},
    "readonly": {"read"},
}


def is_valid_level(level):
    return level in LEVELS


def load_permissions():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def get_level(key):
    return load_permissions().get(key)


def set_level(key, level):
    with FileLock("permissions", timeout=5.0):
        perms = load_permissions()
        perms[key] = level
        write_json(PERMISSIONS_FILE, perms)


def remove_level(key):
    with FileLock("permissions", timeout=5.0):
        perms = load_permissions()
        perms.pop(key, None)
        write_json(PERMISSIONS_FILE, perms)


def check_access(user_id, operation, key, owner, level):
    """Verify access and record the verification in the operation log.

    private: only the owner may access the file.
    full: read, write and delete.
    writable: read and write, no delete.
    readonly: read only.
    """
    effective = level or "private"
    if effective == "private":
        granted = user_id == owner
    else:
        granted = operation in ALLOWED.get(effective, set())
    result = "GRANTED" if granted else "DENIED"
    log_operation(
        user_id,
        "PERMISSION_CHECK",
        key,
        result,
        f"operation={operation} permission={effective} owner={owner}",
    )
    return granted
