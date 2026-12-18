"""Permission levels, access checks and the permission store (config/permissions.json).

Permission semantics (owner always has full access):
  full     - read, write, delete by any user
  writable - read and write by any user, no delete
  readonly - read only
  private  - owner only
"""
from .config import DEFAULT_PERMISSION, PERMISSIONS_FILE, read_json, write_json
from .locks import FileLock
from .logger import log_operation


def check_permission(user, owner, level, operation):
    if user == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False


def verify_access(user, owner, file_id, level, operation):
    """Check access and record the verification in the operation log."""
    granted = check_permission(user, owner, level, operation)
    log_operation(user, "PERMISSION_CHECK", file_id,
                  "GRANTED" if granted else "DENIED",
                  f"operation={operation}; permission={level}")
    return granted


class PermissionStore:
    def __init__(self, timeout):
        self.timeout = float(timeout)

    def get(self, file_id):
        data = read_json(PERMISSIONS_FILE, {})
        return data.get(file_id, DEFAULT_PERMISSION)

    def set(self, file_id, level):
        with FileLock("permissions", timeout=self.timeout):
            data = read_json(PERMISSIONS_FILE, {})
            data[file_id] = level
            write_json(PERMISSIONS_FILE, data)

    def remove(self, file_id):
        with FileLock("permissions", timeout=self.timeout):
            data = read_json(PERMISSIONS_FILE, {})
            if file_id in data:
                del data[file_id]
                write_json(PERMISSIONS_FILE, data)
