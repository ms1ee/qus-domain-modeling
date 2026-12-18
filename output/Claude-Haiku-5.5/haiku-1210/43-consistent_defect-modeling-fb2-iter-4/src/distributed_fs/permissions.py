"""Access-mode rules.

shared   : read, write and delete
writable : read and write (no delete)
readonly : read only
private  : owner only
The owner always has full access.
"""

OP_READ = "read"
OP_WRITE = "write"
OP_DELETE = "delete"

LEVELS = ("writable", "readonly", "private", "shared")
_ALIASES = {"full": "shared"}

_RULES = {
    "shared": frozenset({OP_READ, OP_WRITE, OP_DELETE}),
    "writable": frozenset({OP_READ, OP_WRITE}),
    "readonly": frozenset({OP_READ}),
    "private": frozenset(),
}


def normalize_level(level):
    """Return the canonical permission level, or None if invalid."""
    if not isinstance(level, str):
        return None
    key = level.strip().lower()
    key = _ALIASES.get(key, key)
    return key if key in _RULES else None


def is_allowed(level, is_owner, operation):
    """Return True if a user (owner or not) may perform operation on a file of level."""
    if is_owner:
        return True
    return operation in _RULES.get(level, frozenset())
