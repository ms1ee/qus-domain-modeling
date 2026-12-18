from distributed_fs import logger
from distributed_fs.errors import FSError

LEVELS = ("full", "writable", "readonly", "private")

# Actions allowed for users who are not the owner of the file.
ALLOWED_ACTIONS = {
    "full": frozenset({"read", "write", "delete"}),
    "writable": frozenset({"read", "write"}),
    "readonly": frozenset({"read"}),
    "private": frozenset(),
}


def normalize_level(value):
    level = (value or "").strip().lower()
    if level == "shared":
        level = "full"
    if level not in LEVELS:
        raise FSError("Invalid permission. Use writable, readonly, or private.")
    return level


def check_permission(username, owner, level, action, target, record=True):
    """Return True if `username` may perform `action` on the file.

    The owner always has full access. Verification is recorded in the
    operation log unless record is False.
    """
    if username == owner:
        granted = True
    else:
        granted = action in ALLOWED_ACTIONS.get(level, frozenset())
    if record:
        logger.log_event(
            username,
            "PERMISSION_CHECK",
            target,
            "GRANTED" if granted else "DENIED",
            f"action={action} permission={level}",
        )
    return granted
