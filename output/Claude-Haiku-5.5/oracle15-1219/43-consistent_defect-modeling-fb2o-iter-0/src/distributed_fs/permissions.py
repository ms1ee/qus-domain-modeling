"""Access control: permission levels, checks and the permission store."""
from distributed_fs import paths
from distributed_fs.errors import FileSystemError
from distributed_fs.file_lock import file_lock
from distributed_fs.json_store import read_json, write_json_atomic

DEFAULT_LEVEL = "private"

# User-facing names mapped to the stored permission level.
LEVEL_ALIASES = {
    "shared": "full",
    "full": "full",
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
}


def normalize_level(value):
    """Convert a user supplied permission name to a stored level."""
    key = str(value).strip().lower()
    if key not in LEVEL_ALIASES:
        raise FileSystemError("Invalid permission. Use writable, readonly, private or shared.")
    return LEVEL_ALIASES[key]


def is_allowed(user, owner, level, operation):
    """Return True if user may perform operation (READ, WRITE, DELETE) on a file.

    - The owner may always do everything.
    - full (shared): complete access including deletion.
    - writable: read and write, no deletion.
    - readonly: read only.
    - private: owner only.
    """
    if user == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("READ", "WRITE")
    if level == "readonly":
        return operation == "READ"
    return False


def _load():
    data = read_json(paths.PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def get_level(file_id):
    """Return the permission level of a file identifier."""
    return _load().get(file_id, DEFAULT_LEVEL)


def set_level(file_id, level):
    with file_lock("permissions", wait=10.0):
        data = _load()
        data[file_id] = level
        write_json_atomic(paths.PERMISSIONS_FILE, data)


def remove_level(file_id):
    with file_lock("permissions", wait=10.0):
        data = _load()
        data.pop(file_id, None)
        write_json_atomic(paths.PERMISSIONS_FILE, data)
