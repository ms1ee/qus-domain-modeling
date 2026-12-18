"""Access permission levels stored in config/permissions.json.

Owners always have full access to their files. For other users:
  full      -> read, write, delete
  writable  -> read, write
  readonly  -> read
  private   -> no access
"""
from distributed_fs.jsonio import load_json, save_json
from distributed_fs.locking import FileLock
from distributed_fs.paths import PERMISSIONS_FILE

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_LEVEL = "private"


def is_valid_level(level):
    return level in PERMISSION_LEVELS


def is_allowed(level, is_owner, operation):
    if is_owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False


def _load():
    data = load_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def get_level(identifier):
    value = _load().get(identifier)
    return value if value in PERMISSION_LEVELS else None


def set_level(identifier, level):
    with FileLock("permissions"):
        data = _load()
        data[identifier] = level
        save_json(PERMISSIONS_FILE, data)


def remove_level(identifier):
    with FileLock("permissions"):
        data = _load()
        if identifier in data:
            del data[identifier]
            save_json(PERMISSIONS_FILE, data)
