"""Access rights for the four permission levels.

Rights for non-owners are defined per level in config/permissions.json.
The file owner always has full control over their own file.
"""

from distributed_fs.jsonstore import read_json_file
from distributed_fs.paths import PERMISSION_LEVELS, PERMISSIONS_FILE

OPERATIONS = ("read", "write", "delete")

DEFAULT_RIGHTS = {
    "full": ("read", "write", "delete"),
    "writable": ("read", "write"),
    "readonly": ("read",),
    "private": (),
}


def load_rights():
    rights = {level: set(values) for level, values in DEFAULT_RIGHTS.items()}
    stored = read_json_file(PERMISSIONS_FILE)
    if isinstance(stored, dict):
        for level in PERMISSION_LEVELS:
            value = stored.get(level)
            if isinstance(value, list):
                rights[level] = {op for op in value if op in OPERATIONS}
    return rights


def is_valid_level(level):
    return level in PERMISSION_LEVELS


def allowed(level, operation, username, owner):
    """Return True if username may perform operation on a file with this level and owner."""
    if username == owner:
        return True
    return operation in load_rights().get(level, set())
