"""Access control rules and permission verification."""

from distributed_fs import oplog, registry
from distributed_fs.errors import FileNotFound, PermissionDenied

OP_READ = "read"
OP_WRITE = "write"
OP_DELETE = "delete"


def is_allowed(level, is_owner, operation):
    """Decide whether a user may perform operation on a file.

    - The owner always has full access.
    - full: everyone may read, write and delete.
    - writable: everyone may read and write, but not delete.
    - readonly: everyone may only read.
    - private: only the owner.
    """
    if is_owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in (OP_READ, OP_WRITE)
    if level == "readonly":
        return operation == OP_READ
    return False


def authorize(username, file_name, operation):
    """Resolve the target file and verify access. Returns (file_id, meta).

    Every verification is written to the operation log.
    """
    file_id, meta = registry.resolve_file(username, file_name)
    if file_id is None:
        oplog.log_operation(username, "PERMISSION_CHECK", file_name, "NOT_FOUND", requested=operation)
        raise FileNotFound("File not found.")
    level = registry.get_permission(file_id, meta)
    is_owner = meta.get("owner") == username
    granted = is_allowed(level, is_owner, operation)
    oplog.log_operation(
        username,
        "PERMISSION_CHECK",
        file_name,
        "GRANTED" if granted else "DENIED",
        requested=operation,
        permission=level,
        file_id=file_id,
    )
    if not granted:
        raise PermissionDenied("Permission denied.")
    return file_id, meta
