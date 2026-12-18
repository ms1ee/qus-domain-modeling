"""Permission levels and access verification.

Levels:
  full      - everyone may read, write and delete
  writable  - everyone may read and write, only the owner may delete
  readonly  - everyone may read, only the owner may write or delete
  private   - only the owner may access
The owner always has full access.
"""
from .errors import FSError
from .opslog import log_operation
from .paths import PERMISSIONS_FILE, PERMISSION_LEVELS
from .settings import read_json, update_json

READ = "read"
WRITE = "write"
DELETE = "delete"
DEFAULT_LEVEL = "private"


def all_levels():
    """Return the mapping file identifier -> permission level."""
    return read_json(PERMISSIONS_FILE, {})


def get_level(identifier):
    level = all_levels().get(identifier, DEFAULT_LEVEL)
    return level if level in PERMISSION_LEVELS else DEFAULT_LEVEL


def set_level(identifier, level):
    if level not in PERMISSION_LEVELS:
        raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")

    def mutate(data):
        data[identifier] = level

    update_json(PERMISSIONS_FILE, "permissions", mutate, {})


def remove_level(identifier):
    def mutate(data):
        data.pop(identifier, None)

    update_json(PERMISSIONS_FILE, "permissions", mutate, {})


def is_allowed(username, owner, level, operation):
    if username == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in (READ, WRITE)
    if level == "readonly":
        return operation == READ
    return False


def verify_access(username, identifier, owner, operation, level=None):
    """Check access, log the verification and raise FSError when denied."""
    if level is None:
        level = get_level(identifier)
    allowed = is_allowed(username, owner, level, operation)
    verdict = "ALLOWED" if allowed else "DENIED"
    log_operation(username, "PERMISSION_CHECK", identifier, verdict,
                  f"operation={operation} permission={level}")
    if not allowed:
        raise FSError("Permission denied.")
