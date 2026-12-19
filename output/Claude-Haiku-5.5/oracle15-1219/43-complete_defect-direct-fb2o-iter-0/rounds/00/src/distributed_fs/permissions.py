"""Permission levels and access control.

Owner: always full access.
full:     non-owners may read, write and delete.
writable: non-owners may read and write, but not delete.
readonly: non-owners may only read.
private:  only the owner may access.
"""
from distributed_fs.config import DEFAULT_PERMISSION, PERMISSIONS_FILE
from distributed_fs.utils import log_operation, read_json, update_json


def is_allowed(user_id, owner_id, level, operation):
    if user_id == owner_id:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False  # private or unknown


class PermissionManager:
    def get_level(self, identifier):
        table = read_json(PERMISSIONS_FILE, {})
        if not isinstance(table, dict):
            return DEFAULT_PERMISSION
        return table.get(identifier, DEFAULT_PERMISSION)

    def set_level(self, identifier, level):
        def updater(table):
            table[identifier] = level

        update_json(PERMISSIONS_FILE, {}, updater, "permissions")

    def remove(self, identifier):
        def updater(table):
            table.pop(identifier, None)

        update_json(PERMISSIONS_FILE, {}, updater, "permissions")

    def check(self, user_id, owner_id, identifier, operation):
        """Verify permission and record the verification in the operation log."""
        level = self.get_level(identifier)
        allowed = is_allowed(user_id, owner_id, level, operation)
        log_operation(user_id, "PERMISSION_CHECK", identifier,
                      "GRANTED" if allowed else "DENIED",
                      f"operation={operation}; permission={level}; owner={owner_id}")
        return allowed
