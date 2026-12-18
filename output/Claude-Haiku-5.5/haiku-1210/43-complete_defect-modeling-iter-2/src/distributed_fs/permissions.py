"""Permission levels and access checks.

Owner always has full access. For other users:
  full     -> read, write, delete
  writable -> read, write (no delete)
  readonly -> read only
  private  -> no access
Permission data is stored in config/permissions.json keyed by file identifier.
"""
from distributed_fs import settings
from distributed_fs.exceptions import ValidationError
from distributed_fs.filelock import FileLock
from distributed_fs.logger import record


def validate_level(level):
    if level not in settings.PERMISSION_LEVELS:
        raise ValidationError(
            "Invalid permission. Use one of: full, writable, readonly, private."
        )
    return level


def _load_all():
    data = settings.read_json(settings.PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def get_level(identifier):
    value = _load_all().get(identifier)
    return value if value in settings.PERMISSION_LEVELS else None


def set_level(identifier, level):
    validate_level(level)
    with FileLock("permissions_store", 30):
        data = _load_all()
        data[identifier] = level
        settings.write_json_atomic(settings.PERMISSIONS_FILE, data)


def remove_level(identifier):
    with FileLock("permissions_store", 30):
        data = _load_all()
        if identifier in data:
            del data[identifier]
            settings.write_json_atomic(settings.PERMISSIONS_FILE, data)


def is_allowed(username, owner, level, operation):
    if username == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False  # private or unknown levels


def check_access(username, owner, identifier, operation):
    """Verify access, log the verification and return True when allowed."""
    level = get_level(identifier) or "private"
    allowed = is_allowed(username, owner, level, operation)
    record(
        username,
        f"PERMISSION_CHECK_{operation.upper()}",
        identifier,
        level,
        "GRANTED" if allowed else "DENIED",
    )
    return allowed
