"""Access level definitions and rules."""

LEVELS = ("full", "writable", "readonly", "private")
ACTIONS = ("read", "write", "delete")
DEFAULT_LEVEL = "private"


def is_allowed(level, action, is_owner=False):
    """Return True if an action is permitted for a file with the given level.

    full      - read, write and delete for everyone.
    writable  - read and write for everyone; no deletion.
    readonly  - read only for everyone.
    private   - owner only.
    """
    if action not in ACTIONS:
        return False
    if level == "full":
        return True
    if level == "writable":
        return action in ("read", "write")
    if level == "readonly":
        return action == "read"
    if level == "private":
        return bool(is_owner)
    return False
