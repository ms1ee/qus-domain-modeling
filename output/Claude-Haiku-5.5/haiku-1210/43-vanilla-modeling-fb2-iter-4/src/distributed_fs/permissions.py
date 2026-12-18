"""Permission levels and access control checks."""
from distributed_fs.config import load_permissions, write_json_atomic
from distributed_fs.locking import FileLock
from distributed_fs.logger import log_event
from distributed_fs.paths import LOCK_TIMEOUT_SECONDS, PERMISSIONS_FILE

DEFAULT_LEVEL = "private"


def is_allowed(level, operation, is_owner):
    """Decide whether an operation is allowed.

    The owner always has access. Other users are subject to the level:
      full     -> read, write, delete
      writable -> read, write
      readonly -> read
      private  -> nothing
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


def get_level(identifier):
    """Return the permission level of a file identifier."""
    return load_permissions().get(identifier, DEFAULT_LEVEL)


def check_access(user_id, operation, identifier, owner_id, level=None):
    """Verify access and record the verification in the operation log."""
    if level is None:
        level = get_level(identifier)
    allowed = is_allowed(level, operation, user_id == owner_id)
    log_event(user_id, "PERMISSION_CHECK", identifier,
              "ALLOWED" if allowed else "DENIED",
              "GRANTED" if allowed else "DENIED",
              level, f"operation={operation}")
    return allowed


def set_level(identifier, level):
    """Store the permission level of a file."""
    with FileLock("permissions", wait=LOCK_TIMEOUT_SECONDS,
                  busy_message="Permissions are being updated, please retry later."):
        perms = load_permissions()
        perms[identifier] = level
        write_json_atomic(PERMISSIONS_FILE, perms)


def remove_level(identifier):
    """Remove the permission entry of a file."""
    with FileLock("permissions", wait=LOCK_TIMEOUT_SECONDS,
                  busy_message="Permissions are being updated, please retry later."):
        perms = load_permissions()
        if identifier in perms:
            del perms[identifier]
            write_json_atomic(PERMISSIONS_FILE, perms)
