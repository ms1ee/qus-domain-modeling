"""Permission management: four access levels stored in config/permissions.json."""
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.oplog import log_operation
from distributed_fs.paths import PERMISSIONS_FILE

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

# Operations a non-owner may perform for each level. The owner may always
# perform every operation on their own file.
NON_OWNER_OPERATIONS = {
    "full": {"read", "write", "delete"},
    "writable": {"read", "write"},
    "readonly": {"read"},
    "private": set(),
}


def load_permissions():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def get_level(file_id):
    return load_permissions().get(file_id, "private")


def set_level(file_id, level):
    permissions = load_permissions()
    permissions[file_id] = level
    write_json(PERMISSIONS_FILE, permissions)


def remove_level(file_id):
    permissions = load_permissions()
    if file_id in permissions:
        del permissions[file_id]
        write_json(PERMISSIONS_FILE, permissions)


def check_permission(user, owner, file_id, operation):
    """Verify an operation and record the verification in the operation log."""
    level = get_level(file_id)
    if user == owner:
        allowed = True
    else:
        allowed = operation in NON_OWNER_OPERATIONS.get(level, set())
    result = "GRANTED" if allowed else "DENIED"
    log_operation(user, f"PERMISSION_CHECK:{operation.upper()}", file_id, level, result)
    return allowed
