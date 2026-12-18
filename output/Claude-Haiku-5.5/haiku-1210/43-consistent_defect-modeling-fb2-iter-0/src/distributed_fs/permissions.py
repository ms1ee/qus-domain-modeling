"""Access control: four access modes and verification logging."""
from distributed_fs.errors import PermissionDeniedError, ValidationError
from distributed_fs.logger import log_operation

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_LEVEL = "private"

_ALIASES = {
    "shared": "full",
    "full": "full",
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
}


def normalize_level(value):
    level = _ALIASES.get((value or "").strip().lower())
    if level is None:
        raise ValidationError("Invalid permission. Use writable, readonly, or private.")
    return level


def is_allowed(user, owner, level, action):
    """action is one of 'read', 'write', 'delete'."""
    if user == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return action in ("read", "write")
    if level == "readonly":
        return action == "read"
    return False  # private: owner only


class AccessController:
    def __init__(self, config):
        self.config = config

    def level_of(self, file_id):
        return self.config.load_permissions().get(file_id, DEFAULT_LEVEL)

    def verify(self, user, owner, file_id, action, operation):
        """Check permission, log the verification and raise when denied.
        Returns the permission level of the file."""
        level = self.level_of(file_id)
        allowed = is_allowed(user, owner, level, action)
        log_operation(
            user, operation, file_id, level,
            "allowed" if allowed else "denied",
            "success" if allowed else "failed: permission denied",
        )
        if not allowed:
            raise PermissionDeniedError()
        return level
