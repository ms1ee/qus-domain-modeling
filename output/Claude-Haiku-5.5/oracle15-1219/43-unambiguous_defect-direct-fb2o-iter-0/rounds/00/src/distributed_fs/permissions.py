"""Permission levels, access evaluation and permission logging."""

from distributed_fs.config import DEFAULT_PERMISSION, FULL, PRIVATE, READONLY, WRITABLE
from distributed_fs.logger import log_operation
from distributed_fs.metadata import load_metadata, load_permissions, resolve_file

READ = "read"
WRITE = "write"
DELETE = "delete"


def is_allowed(operation, user, owner, level):
    """Evaluate whether user may perform operation on a file.

    - full: read, write and delete for everyone
    - writable: read and write for everyone, no deletion
    - readonly: read only
    - private: owner only
    """
    if level == PRIVATE:
        return user == owner
    if level == FULL:
        return True
    if level == WRITABLE:
        return operation in (READ, WRITE)
    if level == READONLY:
        return operation == READ
    return False


def check_access(user, operation, identifier, owner, level):
    """Evaluate access and record the verification in the operation log."""
    granted = is_allowed(operation, user, owner, level)
    log_operation(
        user,
        "PERMISSION_CHECK",
        identifier,
        "GRANTED" if granted else "DENIED",
        f"operation={operation} permission={level}",
    )
    return granted


def permission_of(identifier):
    """Return the permission level stored for an identifier."""
    return load_permissions().get(identifier, DEFAULT_PERMISSION)


def lookup_read_access(username, file_name):
    """Resolve file_name for username and check read access.

    Returns (identifier, allowed). identifier is None if the file is unknown.
    """
    meta = load_metadata()
    identifier = resolve_file(meta, username, file_name)
    if identifier is None:
        return None, False
    owner = meta[identifier].get("owner", "")
    allowed = check_access(username, READ, identifier, owner, permission_of(identifier))
    return identifier, allowed
