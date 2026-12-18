"""Permission levels, access rules and file name validation."""
from .errors import ValidationError

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
MAX_NAME_LENGTH = 128
_INVALID_CHARS = set('/\\:*?"<>|')


def validate_file_name(name):
    if not isinstance(name, str) or not name or len(name) > MAX_NAME_LENGTH:
        raise ValidationError("Invalid file name.")
    if name.startswith(".") or name.strip() != name:
        raise ValidationError("Invalid file name.")
    if any(ch in _INVALID_CHARS or ord(ch) < 32 for ch in name):
        raise ValidationError("Invalid file name.")
    return name


def allowed(user, owner, permission, action):
    """Return True if `user` may perform `action` ('read', 'write', 'delete') on a file.

    full:     everyone may read, write and delete.
    writable: everyone may read and write; nobody may delete.
    readonly: everyone may read; only the owner may write or delete.
    private:  only the owner may access the file.
    """
    is_owner = user == owner
    if permission == "full":
        return True
    if permission == "writable":
        return action in ("read", "write")
    if permission == "readonly":
        return action == "read" or is_owner
    if permission == "private":
        return is_owner
    return False
