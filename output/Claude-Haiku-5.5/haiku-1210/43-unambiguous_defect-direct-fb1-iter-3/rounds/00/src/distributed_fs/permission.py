"""Access permission model and verification.

Levels:
  full     - everyone may read, write and delete
  writable - everyone may read and write, deletion is owner only
  readonly - everyone may read only
  private  - only the owner may access
The owner always has full access to their own files.
"""
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonio import read_json, write_json
from distributed_fs.oplog import log_operation
from distributed_fs.paths import PERMISSIONS_FILE

MODES = ("full", "writable", "readonly", "private")
ACTIONS = ("read", "write", "delete")


def load_permissions():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def get_mode(file_id):
    return load_permissions().get(file_id, "private")


def set_mode(file_id, mode):
    if mode not in MODES:
        raise FSError("Invalid permission level.")
    with FileLock("permissions"):
        data = load_permissions()
        data[file_id] = mode
        write_json(PERMISSIONS_FILE, data)


def remove_mode(file_id):
    with FileLock("permissions"):
        data = load_permissions()
        data.pop(file_id, None)
        write_json(PERMISSIONS_FILE, data)


def check_access(username, owner, mode, action):
    """Pure access decision without logging."""
    if username == owner:
        return True
    if mode == "full":
        return True
    if mode == "writable":
        return action in ("read", "write")
    if mode == "readonly":
        return action == "read"
    return False  # private (or unknown level)


def verify_access(username, owner, file_id, mode, action):
    """Check access and record the verification in the operation log."""
    granted = check_access(username, owner, mode, action)
    log_operation(
        username,
        "PERMISSION_CHECK",
        file_id,
        "GRANTED" if granted else "DENIED",
        {"action": action, "level": mode},
    )
    return granted
