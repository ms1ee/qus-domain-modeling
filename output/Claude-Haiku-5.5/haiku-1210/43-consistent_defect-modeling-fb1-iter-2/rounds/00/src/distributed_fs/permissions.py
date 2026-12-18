"""Access permission levels and checks.

Levels: full (shared: read, write, delete), writable (read, write),
readonly (read), private (owner only). The owner always has full access.
"""

import os

from distributed_fs.filelock import FileLock
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.logger import log_event
from distributed_fs.paths import PERMISSIONS_CONFIG_FILE, PERMISSIONS_LOCK_FILE

FULL = "full"
WRITABLE = "writable"
READONLY = "readonly"
PRIVATE = "private"
PERMISSION_LEVELS = (FULL, WRITABLE, READONLY, PRIVATE)
DEFAULT_LEVEL = PRIVATE

_ALIASES = {
    "full": FULL,
    "shared": FULL,
    "writable": WRITABLE,
    "readonly": READONLY,
    "private": PRIVATE,
}

_ACTION_LEVELS = {
    "read": (FULL, WRITABLE, READONLY),
    "write": (FULL, WRITABLE),
    "delete": (FULL,),
}


def normalize_permission(value):
    """Return the canonical permission level, or None if invalid."""
    if not isinstance(value, str):
        return None
    return _ALIASES.get(value.strip().lower())


def load_permissions():
    data = read_json(PERMISSIONS_CONFIG_FILE, {})
    return data if isinstance(data, dict) else {}


def get_permission(file_id):
    return load_permissions().get(file_id, DEFAULT_LEVEL)


def _update(mutator):
    with FileLock(PERMISSIONS_LOCK_FILE, os.getpid(), wait=10.0,
                  busy_message="Permission store is busy, please retry later."):
        data = load_permissions()
        mutator(data)
        write_json(PERMISSIONS_CONFIG_FILE, data)


def set_permission(file_id, level):
    _update(lambda data: data.__setitem__(file_id, level))


def remove_permission(file_id):
    _update(lambda data: data.pop(file_id, None))


def check_access(user_id, owner_id, file_id, action):
    """Verify access for an action ("read", "write", "delete").

    The verification is recorded in the operation log.
    Returns True when access is granted.
    """
    level = get_permission(file_id)
    if user_id == owner_id:
        allowed = True
    else:
        allowed = level in _ACTION_LEVELS[action]
    log_event(
        user_id,
        "PERMISSION_CHECK",
        file_id,
        "GRANTED" if allowed else "DENIED",
        f"action={action}, permission={level}, owner={owner_id}",
    )
    return allowed
