"""Permission levels and access-control checks."""

from distributed_fs.errors import FSError
from distributed_fs.logger import log_event


def normalize_permission(value):
    """Map a user-supplied permission string to a stored permission level."""
    level = str(value).lower()
    if level in ("full", "shared"):
        return "full"
    if level in ("writable", "readonly", "private"):
        return level
    raise FSError(
        "Invalid permission. Use writable, readonly, private (or shared)."
    )


def is_allowed(username, meta, action):
    """Return True if username may perform action (read/write/delete).

    Rules:
      owner    : everything
      full     : everything for everyone
      writable : read and write for everyone; delete only by owner
      readonly : read for everyone; write and delete only by owner
      private  : owner only
    """
    if meta.get("owner") == username:
        return True
    level = meta.get("permission")
    if level == "full":
        return True
    if level == "writable":
        return action in ("read", "write")
    if level == "readonly":
        return action == "read"
    return False


def check_permission(username, file_id, meta, action):
    """Verify access, log the verification, and raise on denial."""
    allowed = is_allowed(username, meta, action)
    result = "GRANTED" if allowed else "DENIED"
    log_event(
        username,
        "PERMISSION_CHECK",
        file_id,
        result,
        f"operation={action} permission={meta.get('permission')} "
        f"owner={meta.get('owner')}",
    )
    if not allowed:
        raise FSError("Permission denied.")
