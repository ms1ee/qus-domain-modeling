"""File permission storage (config/permissions.json) and access checks.

Access matrix (the owner always has every right):
  read   : full, writable, readonly
  write  : full, writable
  delete : full
  private: owner only
"""

from distributed_fs import config, paths
from distributed_fs.json_store import JsonStore

_STORE = JsonStore(paths.PERMISSIONS_FILE, "permissions", dict)

OPERATION_ALLOWED = {
    "read": {"full", "writable", "readonly"},
    "write": {"full", "writable"},
    "delete": {"full"},
}


def is_valid_level(level):
    return level in config.PERMISSION_LEVELS


def set_permission(identifier, level):
    def mutate(data):
        data[identifier] = {"permission": level}
    _STORE.update(mutate)


def get_permission(identifier):
    entry = _STORE.read().get(identifier)
    if isinstance(entry, dict) and entry.get("permission") in config.PERMISSION_LEVELS:
        return entry["permission"]
    return "private"


def remove_permission(identifier):
    def mutate(data):
        data.pop(identifier, None)
    _STORE.update(mutate)


def check(user, owner, level, operation):
    """Return True if user may perform operation on a file with the given owner and level."""
    if user == owner:
        return True
    return level in OPERATION_ALLOWED.get(operation, set())
