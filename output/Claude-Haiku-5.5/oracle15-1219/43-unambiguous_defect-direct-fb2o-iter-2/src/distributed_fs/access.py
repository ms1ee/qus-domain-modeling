"""Permission levels, permission storage and access verification.

Levels:
  full      - owner, plus other users may read, write and delete
  writable  - owner, plus other users may read and write (no delete)
  readonly  - owner, plus other users may read only
  private   - owner only
"""

from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation
from distributed_fs.paths import PERMISSIONS_FILE, read_json, write_json
from distributed_fs.storage import load_metadata


def load_permissions():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def save_permissions(permissions):
    write_json(PERMISSIONS_FILE, permissions)


def get_permission(file_id):
    return load_permissions().get(file_id, "private")


def set_permission(file_id, level):
    permissions = load_permissions()
    permissions[file_id] = level
    save_permissions(permissions)


def remove_permission(file_id):
    permissions = load_permissions()
    if file_id in permissions:
        del permissions[file_id]
        save_permissions(permissions)


def can_access(username, owner, level, operation):
    if username == owner:
        return True
    if level == "full":
        return operation in ("read", "write", "delete")
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False


def resolve_file(username, file_name, metadata):
    """Resolve a command file name to a file id.

    Prefers the current user's file, then any file with that name, then a
    literal file id.
    """
    own_id = f"{username}_{file_name}"
    if own_id in metadata:
        return own_id
    if file_name in metadata:
        return file_name
    matches = sorted(fid for fid, entry in metadata.items() if entry.get("name") == file_name)
    return matches[0] if matches else None


def authorize(username, file_name, operation):
    """Verify that *username* may perform *operation* on *file_name*.

    Logs the verification and returns the resolved file id.
    """
    metadata = load_metadata()
    file_id = resolve_file(username, file_name, metadata)
    if file_id is None:
        raise FSError("File not found.")
    entry = metadata[file_id]
    level = get_permission(file_id)
    allowed = can_access(username, entry.get("owner"), level, operation)
    log_operation(
        username,
        "PERMISSION_CHECK",
        file_id,
        "GRANTED" if allowed else "DENIED",
        f"operation={operation} permission={level} verified={'yes' if allowed else 'no'}",
    )
    if not allowed:
        raise FSError("Permission denied.")
    return file_id
