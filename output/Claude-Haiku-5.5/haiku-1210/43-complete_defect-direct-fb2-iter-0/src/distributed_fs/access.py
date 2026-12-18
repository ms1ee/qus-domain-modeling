"""Permission levels, access rules and permission storage."""
from distributed_fs.errors import DFSError
from distributed_fs.locking import FileLock
from distributed_fs.oplog import log_operation
from distributed_fs.paths import PERMISSION_LEVELS, PERMISSIONS_FILE
from distributed_fs.settings import read_json, write_json_atomic

DEFAULT_PERMISSION = "private"


def normalize_permission(value):
    """Return a canonical permission level or raise DFSError."""
    level = str(value).strip().lower()
    if level not in PERMISSION_LEVELS:
        raise DFSError("Invalid permission. Use one of: full, writable, readonly, private.")
    return level


def is_allowed(user, operation, owner, permission):
    """Pure access rule.

    read:   owner, or any user when permission is full/writable/readonly
    write:  owner, or any user when permission is full/writable
    delete: any user when permission is full; otherwise the owner, unless
            the permission is writable (writable forbids deletion)
    """
    is_owner = user == owner
    if operation == "read":
        return is_owner or permission in ("full", "writable", "readonly")
    if operation == "write":
        return is_owner or permission in ("full", "writable")
    if operation == "delete":
        return permission == "full" or (is_owner and permission != "writable")
    return False


def authorize(user, operation, owner, file_name, permission, client_id=None):
    """Verify access, log the verification and raise on denial."""
    allowed = is_allowed(user, operation, owner, permission)
    log_operation(
        "PERMISSION_CHECK",
        user=user,
        client=client_id,
        target=f"{owner}_{file_name}",
        permission=permission,
        result="ALLOWED" if allowed else "DENIED",
        detail=f"operation={operation}",
    )
    if not allowed:
        raise DFSError("Permission denied.")


class PermissionStore:
    """Permission levels keyed by file identifier ({owner}_{name})."""

    def __init__(self, timeout):
        self._lock = FileLock("permissions", timeout)

    def _load(self):
        data = read_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def get(self, identifier):
        return self._load().get(identifier, DEFAULT_PERMISSION)

    def _update(self, mutate):
        if not self._lock.acquire(wait=5.0):
            raise DFSError("System is busy, please retry later.")
        try:
            data = self._load()
            mutate(data)
            write_json_atomic(PERMISSIONS_FILE, data)
        finally:
            self._lock.release()

    def set(self, identifier, permission):
        self._update(lambda d: d.__setitem__(identifier, permission))

    def remove(self, identifier):
        self._update(lambda d: d.pop(identifier, None))
