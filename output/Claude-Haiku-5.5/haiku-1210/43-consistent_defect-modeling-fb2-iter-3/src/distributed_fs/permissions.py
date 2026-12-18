"""Permission levels and access rules."""
from distributed_fs.config import DEFAULT_PERMISSION_POLICY

LEVEL_ALIASES = {
    "shared": "full",
    "full": "full",
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
}

PERMISSION_CHOICES = ("writable", "readonly", "private", "shared")


def normalize_level(value):
    """Map a user-supplied permission name to a stored level, or None if invalid."""
    if value is None:
        return None
    return LEVEL_ALIASES.get(str(value).strip().lower())


def is_allowed(policy, operation, is_owner, level):
    """Return True if the operation is permitted for the given requester."""
    if is_owner:
        return operation in policy.get("owner", DEFAULT_PERMISSION_POLICY["owner"])
    levels = policy.get("levels", DEFAULT_PERMISSION_POLICY["levels"])
    return operation in levels.get(level, [])
