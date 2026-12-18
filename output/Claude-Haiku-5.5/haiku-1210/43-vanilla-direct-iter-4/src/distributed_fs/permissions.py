"""Permission levels and access control with operation-log auditing."""

import os

from .config import LOCKS_DIR, PERMISSIONS_FILE, PERMISSION_LEVELS, FSError, read_json, write_json
from .filelock import FileLock
from .logger import log_operation


def is_allowed(level, is_owner, operation):
    """Access rules:
    - owner: always allowed
    - full: read, write, delete
    - writable: read, write (no delete)
    - readonly: read only
    - private: owner only
    """
    if is_owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False


class PermissionManager:
    def __init__(self, path=PERMISSIONS_FILE):
        self.path = path
        self.lock = FileLock(os.path.join(LOCKS_DIR, "permissions.lock"))

    def _files(self):
        data = read_json(self.path, {"files": {}})
        files = data.get("files") if isinstance(data, dict) else None
        return files if isinstance(files, dict) else {}

    def _store(self, files):
        write_json(self.path, {"files": files})

    def get_level(self, ident):
        level = self._files().get(ident, "private")
        return level if level in PERMISSION_LEVELS else "private"

    def set_level(self, ident, level):
        with self.lock:
            files = self._files()
            files[ident] = level
            self._store(files)

    def remove(self, ident):
        with self.lock:
            files = self._files()
            if ident in files:
                del files[ident]
                self._store(files)

    def check(self, username, owner, ident, operation):
        level = self.get_level(ident)
        granted = is_allowed(level, username == owner, operation)
        log_operation(username, "PERMISSION_CHECK", ident,
                      "GRANTED" if granted else "DENIED",
                      f"operation={operation} permission={level}")
        return granted

    def require(self, username, owner, ident, operation):
        if not self.check(username, owner, ident, operation):
            raise FSError("Permission denied.")
