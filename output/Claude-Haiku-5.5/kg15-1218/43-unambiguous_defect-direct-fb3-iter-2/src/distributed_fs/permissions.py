"""Permission levels and access control rules.

Levels:
  full      - owner always; others may read, write and delete
  writable  - owner always; others may read and write, not delete
  readonly  - owner always; others may only read
  private   - owner only
"""

from distributed_fs.config import PERMISSION_LEVELS, PERMISSIONS_FILE
from distributed_fs.jsonstore import read_json, update_json


def is_allowed(user, owner, level, operation):
    """Decide whether ``user`` may perform ``operation`` ("read", "write", "delete")."""
    if user == owner:
        return True
    if level not in PERMISSION_LEVELS or level == "private":
        return False
    if operation == "read":
        return True
    if operation == "write":
        return level in ("full", "writable")
    if operation == "delete":
        return level == "full"
    return False


def get_permission(identifier):
    return read_json(PERMISSIONS_FILE, {}).get(identifier)


def set_permission(identifier, level):
    def mutate(perms):
        perms[identifier] = level

    update_json(PERMISSIONS_FILE, {}, mutate)


def remove_permission(identifier):
    def mutate(perms):
        perms.pop(identifier, None)

    update_json(PERMISSIONS_FILE, {}, mutate)
