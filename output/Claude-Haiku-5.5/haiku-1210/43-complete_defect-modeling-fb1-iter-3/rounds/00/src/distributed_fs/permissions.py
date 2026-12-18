"""Access modes and permission storage (config/permissions.json).

Modes:
  full      - everyone may read, write and delete
  writable  - everyone may read and write, nobody may delete
  readonly  - everyone may read only
  private   - only the owner may read, write and delete
"""
from distributed_fs.common import DEFAULT_OPERATION_TIMEOUT, LOCK_WAIT_SECONDS, read_json, write_json
from distributed_fs.locks import locked
from distributed_fs.paths import PERMISSIONS_FILE

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_LEVEL = "private"
_PERMISSION_RESOURCE = "permissions"


def is_allowed(level, is_owner, operation):
    """Decide whether a user may perform operation ('read', 'write' or 'delete')."""
    if level == "private":
        return is_owner
    if operation == "read":
        return True
    if operation == "write":
        return level in ("full", "writable")
    if operation == "delete":
        return level == "full"
    return False


def _load():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def get_level(file_id):
    return _load().get(file_id, DEFAULT_LEVEL)


def set_level(file_id, level):
    with locked(_PERMISSION_RESOURCE, "Permission store is busy, please retry later.",
                LOCK_WAIT_SECONDS, DEFAULT_OPERATION_TIMEOUT):
        data = _load()
        data[file_id] = level
        write_json(PERMISSIONS_FILE, data)


def remove_level(file_id):
    with locked(_PERMISSION_RESOURCE, "Permission store is busy, please retry later.",
                LOCK_WAIT_SECONDS, DEFAULT_OPERATION_TIMEOUT):
        data = _load()
        data.pop(file_id, None)
        write_json(PERMISSIONS_FILE, data)
