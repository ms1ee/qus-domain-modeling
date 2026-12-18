"""Permission levels, access checks and file name validation."""

from distributed_fs.errors import InvalidRequest

_ALIASES = {
    "shared": "shared",
    "full": "shared",
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
}
_INVALID_CHARS = set('<>:"/\\|?*')


def normalize_permission(value):
    """Map user input to a stored permission level."""
    key = (value or "").strip().lower()
    if key not in _ALIASES:
        raise InvalidRequest("Invalid permission. Use writable, readonly, private, or shared.")
    return _ALIASES[key]


def check_permission(username, owner, operation, level):
    """Return True if the user may perform operation (read/write/delete) on the file.

    - The owner always has full access.
    - shared: any user has full access, including deletion.
    - writable: other users may read and write, but not delete.
    - readonly: other users may only read.
    - private: only the owner.
    """
    if username == owner:
        return True
    if level == "shared":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False


def validate_file_name(name):
    """Reject empty, overly long, or path-unsafe file names."""
    if not name or name in (".", ".."):
        raise InvalidRequest("Invalid file name.")
    if len(name) > 200:
        raise InvalidRequest("File name is too long.")
    if any(ch in _INVALID_CHARS for ch in name) or any(ord(ch) < 32 for ch in name):
        raise InvalidRequest("File name contains invalid characters.")
