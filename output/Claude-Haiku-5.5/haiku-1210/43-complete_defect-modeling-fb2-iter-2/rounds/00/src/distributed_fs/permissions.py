"""Access-control rules for the four permission levels.

- full:     owner, and every user, may read, write and delete.
- writable: every user may read and write, but not delete.
- readonly: every user may only read.
- private:  only the owner may access the file.

The owner always has complete access to their own files.
"""

from distributed_fs.settings import PERMISSION_LEVELS

OP_READ = "read"
OP_WRITE = "write"
OP_DELETE = "delete"

_RULES = {
    "full": frozenset({OP_READ, OP_WRITE, OP_DELETE}),
    "writable": frozenset({OP_READ, OP_WRITE}),
    "readonly": frozenset({OP_READ}),
    "private": frozenset(),
}


def is_valid_level(level):
    return level in PERMISSION_LEVELS


def is_allowed(owner, level, username, operation):
    """Return True if ``username`` may perform ``operation`` on a file."""
    if username == owner:
        return True
    return operation in _RULES.get(level, frozenset())
